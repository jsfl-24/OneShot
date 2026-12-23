"""Regression tests for scene-level replacement and edit protection."""

from datetime import UTC, datetime

import pytest
from sqlalchemy import event
from sqlmodel import Session, SQLModel, create_engine

from oneshot.db_models import ProductionConstraints as StoredConstraints
from oneshot.db_models import Project, Scene, Screenplay, Shot
from oneshot.schemas import ProductionConstraints, ShotUpdate
from oneshot.services import shot_service as service
from oneshot.services.errors import ConflictError
from tests.test_services import _ai, _scene


@pytest.fixture
def db(tmp_path):
    engine = create_engine(f"sqlite:///{tmp_path / 'replacement.db'}")
    SQLModel.metadata.create_all(engine)
    with Session(engine) as session:
        session.add(Project(id=1, name="Film"))
        session.add(StoredConstraints(
            project_id=1, confirmed_at=datetime.now(UTC), available_lenses=["50mm"],
            camera_movement_allowed=["Static"], high_angle_possible=False, low_angle_possible=False,
        ))
        session.add(
            Screenplay(
                id=1,
                project_id=1,
                filename="script.txt",
                format="txt",
                source_path="script.txt",
                extracted_text="",
            )
        )
        session.add(_scene(id=1))
        session.commit()
        yield session
    engine.dispose()


def _mock(monkeypatch, candidates):
    async def generate(*args, **kwargs):
        return candidates

    monkeypatch.setattr(service, "generate_shots", generate)


def _stored(db):
    db.expire_all()
    return [shot.model_dump() for shot in service.list_shots(1, db)]


@pytest.mark.parametrize("candidates", [[], [_ai(lens="35mm")], [_ai(), _ai(lens="35mm")]])
async def test_unusable_replacement_preserves_all_drafts(db, monkeypatch, candidates):
    _mock(monkeypatch, [_ai(), _ai()])
    await service.generate_shots_for_scene(db, 1)
    before = _stored(db)
    _mock(monkeypatch, candidates)
    with pytest.raises(ValueError, match="Scene 1"):
        await service.generate_shots_for_scene(db, 1, replace_existing=True)
    assert _stored(db) == before


async def test_rollback_failed_insert(db, monkeypatch):
    _mock(monkeypatch, [_ai(), _ai()])
    await service.generate_shots_for_scene(db, 1)
    before = _stored(db)

    def fail(*args):
        raise RuntimeError("insert failed")

    event.listen(Shot, "before_insert", fail)
    try:
        with pytest.raises(RuntimeError, match="insert failed"):
            await service.generate_shots_for_scene(db, 1, replace_existing=True)
    finally:
        event.remove(Shot, "before_insert", fail)
    assert _stored(db) == before


async def test_provider_failure_preserves_drafts_and_hides_raw_output(db, monkeypatch):
    _mock(monkeypatch, [_ai()])
    await service.generate_shots_for_scene(db, 1)
    before = _stored(db)

    async def invalid(*args, **kwargs):
        raise ValueError("Shot 2 failed validation: private text")

    monkeypatch.setattr(service, "generate_shots", invalid)
    with pytest.raises(ValueError, match="Scene 1.*Shot 2") as exc:
        await service.generate_shots_for_scene(db, 1, replace_existing=True)
    assert "private" not in str(exc.value)
    assert _stored(db) == before


@pytest.mark.parametrize("change", ["approval", "edit", "constraints", "scene", "location"])
async def test_concurrent_changes_win_over_inference(db, monkeypatch, change):
    _mock(monkeypatch, [_ai(), _ai()])
    plan = await service.generate_shots_for_scene(db, 1)
    original_id = plan.shots[0].id
    expected = []

    async def concurrent(*args, **kwargs):
        with Session(db.get_bind()) as writer:
            if change == "approval":
                service.approve_shot(original_id, writer)
            elif change == "edit":
                service.update_shot(original_id, ShotUpdate(duration=11), writer)
            elif change == "constraints":
                service.set_constraints(
                    writer, 1, 1, ProductionConstraints(available_lenses=["85mm"])
                )
            elif change == "location":
                current = writer.get(Scene, 1)
                current.main_location_override = "OTHER ROOM"
                current.setting_override = "INT"
                writer.commit()
            else:
                writer.get(Scene, 1).location = "NEW LOCATION"
                writer.commit()
            expected.extend(_stored(writer))
        return [_ai()]

    monkeypatch.setattr(service, "generate_shots", concurrent)
    with pytest.raises(ConflictError, match="changed"):
        await service.generate_shots_for_scene(db, 1, replace_existing=True)
    assert _stored(db) == expected


async def test_batch_rechecks_pending_scene_before_inference(db, monkeypatch):
    db.add(_scene(id=2, scene_number=2))
    db.commit()
    _mock(monkeypatch, [_ai()])
    plans = await service.generate_shots_for_screenplay(db, 1)
    second = plans[1].shots[0].id
    calls = []

    async def concurrent(*args, **kwargs):
        calls.append(1)
        with Session(db.get_bind()) as writer:
            service.update_shot(second, ShotUpdate(duration=10), writer)
        return [_ai(duration=12)]

    monkeypatch.setattr(service, "generate_shots", concurrent)
    with pytest.raises(ConflictError, match="Scene 2"):
        await service.generate_shots_for_screenplay(db, 1, replace_existing=True)
    assert len(calls) == 1
    assert service.list_shots(1, db)[0].duration == 12
    assert service.list_shots(2, db)[0].duration == 10


async def test_order_history_and_readonly_approved_neighbors(db, monkeypatch):
    _mock(monkeypatch, [_ai()] + [_ai(is_establishing=False)] * 4)
    plan = await service.generate_shots_for_scene(db, 1)
    a, b, c, d, e = [s.id for s in plan.shots]
    service.approve_shot(a, db)
    service.approve_shot(b, db)
    db.get(Shot, c).manually_edited = None
    db.get(Shot, d).manually_edited = None
    db.commit()
    before = _stored(db)
    preview = service.replacement_preview(db, scene_id=1)
    assert preview["scenes"][0]["unknown_count"] == 2
    service.reorder_shots(c, [c, d, e], db)
    assert _stored(db) == before
    service.update_shot(e, ShotUpdate(director_notes="Save this"), db)
    service.reorder_shots(c, [e, d, c], db)
    state = service.replacement_preview(db, scene_id=1)
    assert state["scenes"] == [
        {"scene_id": 1, "scene_number": 1, "edited_count": 2, "unknown_count": 1}
    ]
    assert _stored(db)[:2] == before[:2]
    service.delete_shot(e, db)
    remaining = _stored(db)
    assert remaining[:2] == before[:2]
    assert [row["manually_edited"] for row in remaining[2:]] == [None, True]
    _mock(monkeypatch, [_ai(characters=["UNEXPECTED"], is_establishing=False)])
    token = service.replacement_preview(db, scene_id=1)["snapshot_id"]
    result = await service.generate_shots_for_scene(
        db, 1, replace_existing=True, confirmed_snapshot_id=token
    )
    assert result.warnings and "UNEXPECTED" in result.warnings[0]
    assert _stored(db)[:2] == before[:2]
    assert _stored(db)[2]["manually_edited"] is False
    assert result.shots[2].shot_number == 3
    assert "Shot 02" in result.shots[2].continuity_notes
