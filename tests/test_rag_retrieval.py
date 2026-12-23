"""Tests for the retrieval layer (M6.3)."""

from unittest.mock import AsyncMock, MagicMock

import pytest

from oneshot.db_models import Scene, Screenplay
from oneshot.rag.knowledge import KnowledgeChunk
from oneshot.rag.retrieval import RetrievalError, build_query_text, retrieve_knowledge
from oneshot.schemas import CameraMovement

KNOWLEDGE_PAYLOAD = {
    "title": "Establishing Shot",
    "body": "Open on the location before cutting in.",
    "category": "shot_type",
}


def _screenplay(**overrides) -> Screenplay:
    base = {
        "id": 1,
        "project_id": 1,
        "filename": "test.txt",
        "format": "txt",
        "source_path": "/tmp/test.txt",
        "extracted_text": "test",
        "one_liner": "A tale of two cities",
        "genre": "Drama",
        "story_abstract": "A story of love and war",
        "characters": ["John", "Jane"],
        "analyzed": True,
    }
    base.update(overrides)
    return Screenplay(**base)


def _scene(**overrides) -> Scene:
    base = {
        "id": 1,
        "screenplay_id": 1,
        "project_id": 1,
        "scene_number": 1,
        "heading": "EXT. STREET - AFTERNOON",
        "location": "Main Street",
        "time_of_day": "AFTERNOON",
        "raw_text": "Some raw text",
        "characters": ["John"],
        "actions": ["Walking"],
        "dialogue": ["Hello"],
        "narrative_context": "A man walks down the street.",
        "analyzed": True,
    }
    base.update(overrides)
    return Scene(**base)


def _patch_services(monkeypatch, scene, screenplay, constraints):
    monkeypatch.setattr(
        "oneshot.services.scene_service.get_scene", MagicMock(return_value=scene)
    )
    monkeypatch.setattr(
        "oneshot.services.screenplay_service.get_screenplay",
        MagicMock(return_value=screenplay),
    )
    monkeypatch.setattr(
        "oneshot.services.shot_service.effective_constraints",
        MagicMock(return_value=constraints),
    )


def _patch_store(monkeypatch):
    mock_store = MagicMock()
    mock_store.search = MagicMock(return_value=[KNOWLEDGE_PAYLOAD])
    mock_store.close = MagicMock()
    monkeypatch.setattr(
        "oneshot.rag.retrieval.open_store", MagicMock(return_value=mock_store)
    )
    return mock_store


class TestBuildQueryText:
    def test_build_query_text_populates_all_sections(self):
        constraints = {
            "location_constraints": "Urban",
            "equipment_constraints": "Handheld",
            "director_preferences": "naturalistic",
        }

        result = build_query_text(_screenplay(), _scene(), constraints)

        assert "Genre: Drama" in result
        assert "Story: A story of love and war" in result
        assert "Scene Heading: EXT. STREET - AFTERNOON" in result
        assert "Context: A man walks down the street." in result
        assert "Location Constraints: Urban" in result
        assert "Equipment: Handheld" in result
        assert "Preferences: naturalistic" in result

    def test_build_query_text_truncates_to_query_max_length(self, monkeypatch):
        monkeypatch.setattr(
            "oneshot.rag.retrieval.settings.RAG_QUERY_MAX_LENGTH", 50
        )

        result = build_query_text(_screenplay(), _scene(), {})

        assert len(result) == 50

    def test_build_query_text_with_minimal_fields(self):
        result = build_query_text(
            _screenplay(
                one_liner=None,
                genre=None,
                story_abstract=None,
                characters=[],
                analyzed=False,
            ),
            _scene(narrative_context=None, analyzed=False),
            {},
        )

        assert "Scene Heading: EXT. STREET - AFTERNOON" in result
        assert "Context:" not in result


class TestRetrieveKnowledge:
    async def test_retrieve_knowledge_success(self, monkeypatch):
        scene_id = 1
        scene = _scene(id=scene_id)
        session = MagicMock()
        _patch_services(monkeypatch, scene, _screenplay(), {})
        mock_embed = AsyncMock(return_value=[0.1, 0.2, 0.3])
        monkeypatch.setattr("oneshot.rag.retrieval.embed_text", mock_embed)
        mock_store = _patch_store(monkeypatch)

        result = await retrieve_knowledge(scene_id, session)

        assert len(result) == 1
        assert isinstance(result[0], KnowledgeChunk)
        assert result[0].title == "Establishing Shot"
        mock_embed.assert_called_once()
        call_kwargs = mock_store.search.call_args.kwargs
        assert call_kwargs["limit"] == 5
        assert call_kwargs["query_filter"] is None
        mock_store.close.assert_called_once()

    async def test_retrieve_knowledge_missing_scene(self, monkeypatch):
        monkeypatch.setattr(
            "oneshot.services.scene_service.get_scene", MagicMock(return_value=None)
        )

        with pytest.raises(RetrievalError, match="Scene 1 not found"):
            await retrieve_knowledge(1, MagicMock())

    async def test_retrieve_knowledge_missing_screenplay(self, monkeypatch):
        _patch_services(monkeypatch, _scene(), None, {})

        with pytest.raises(RetrievalError, match="Screenplay 1 not found"):
            await retrieve_knowledge(1, MagicMock())

    async def test_retrieve_knowledge_filter_for_static_only(self, monkeypatch):
        _patch_services(
            monkeypatch,
            _scene(),
            _screenplay(),
            {"camera_movement_allowed": []},
        )
        monkeypatch.setattr(
            "oneshot.rag.retrieval.embed_text", AsyncMock(return_value=[0.1, 0.2, 0.3])
        )
        mock_store = _patch_store(monkeypatch)

        await retrieve_knowledge(1, MagicMock(), {"camera_movement_allowed": [CameraMovement.STATIC]})

        query_filter = mock_store.search.call_args.kwargs["query_filter"]
        assert query_filter is not None
        assert query_filter.must_not
        condition = query_filter.must_not[0]
        assert condition.key == "category"
        assert condition.match.value == "movement"

    async def test_retrieve_knowledge_no_movement_filter_when_movement_allowed(
        self, monkeypatch
    ):
        _patch_services(
            monkeypatch,
            _scene(),
            _screenplay(),
            {"camera_movement_allowed": ["Static", "Dolly"]},
        )
        monkeypatch.setattr(
            "oneshot.rag.retrieval.embed_text", AsyncMock(return_value=[0.1, 0.2, 0.3])
        )
        mock_store = _patch_store(monkeypatch)

        await retrieve_knowledge(1, MagicMock())

        assert mock_store.search.call_args.kwargs["query_filter"] is None

    async def test_retrieve_knowledge_embed_text_failure(self, monkeypatch):
        _patch_services(monkeypatch, _scene(), _screenplay(), {})
        monkeypatch.setattr(
            "oneshot.rag.retrieval.embed_text",
            AsyncMock(side_effect=Exception("Embedding service down")),
        )

        with pytest.raises(RetrievalError, match="Could not embed retrieval query"):
            await retrieve_knowledge(1, MagicMock())

    async def test_retrieve_knowledge_store_failure(self, monkeypatch):
        _patch_services(monkeypatch, _scene(), _screenplay(), {})
        monkeypatch.setattr(
            "oneshot.rag.retrieval.embed_text", AsyncMock(return_value=[0.1, 0.2, 0.3])
        )
        monkeypatch.setattr(
            "oneshot.rag.retrieval.open_store",
            MagicMock(side_effect=RuntimeError("local store locked")),
        )

        with pytest.raises(RetrievalError, match="Knowledge store search failed"):
            await retrieve_knowledge(1, MagicMock())

    async def test_retrieve_knowledge_invalid_payload_fails(self, monkeypatch):
        _patch_services(monkeypatch, _scene(), _screenplay(), {})
        monkeypatch.setattr(
            "oneshot.rag.retrieval.embed_text", AsyncMock(return_value=[0.1, 0.2, 0.3])
        )
        mock_store = MagicMock()
        mock_store.search = MagicMock(return_value=[{"title": "x"}])
        mock_store.close = MagicMock()
        monkeypatch.setattr(
            "oneshot.rag.retrieval.open_store", MagicMock(return_value=mock_store)
        )

        with pytest.raises(RetrievalError, match="failed validation"):
            await retrieve_knowledge(1, MagicMock())
