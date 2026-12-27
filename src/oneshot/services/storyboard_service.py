"""Generate storyboard prompts without writing to the shot plan."""

from sqlmodel import Session

from oneshot.ai import storyboard, storyboard_image
from oneshot.db_models import Scene, Shot
from oneshot.schemas import StoryboardPrompt, StoryboardPromptText
from oneshot.services.errors import ConflictError, NotFoundError
from oneshot.services.locations import location_identity


def _approved_context(
    shot_id: int, session: Session, *, for_prompt: bool = False,
) -> tuple[dict, dict]:
    shot = session.get(Shot, shot_id)
    scene = session.get(Scene, shot.scene_id) if shot else None
    if shot is None or scene is None:
        raise NotFoundError(f"Shot {shot_id} not found")
    if shot.status != "approved":
        raise ConflictError("Approve this shot before generating a storyboard.")
    context = {
        "heading": scene.heading,
        "setting": scene.setting_override,
        "location": scene.main_location_override or scene.location,
    }
    if for_prompt:
        setting, location = location_identity(scene)
        if scene.main_location_override is None:
            location = scene.location.strip() or location
        context.update(setting=setting, location=location, time_of_day=scene.time_of_day)
    return shot.model_dump(), context


async def generate_prompt(shot_id: int, session: Session) -> StoryboardPrompt:
    shot, scene = _approved_context(shot_id, session, for_prompt=True)
    session.rollback()
    prompt = await storyboard.generate_prompt({
        # The original slugline can contradict the corrected scene data.
        **{key: value for key, value in scene.items() if key != "heading"},
        **{field: shot[field] for field in (
            "shot_type", "camera_angle", "lens", "is_establishing",
            "characters", "action", "visual_description", "continuity_notes", "director_notes",
        )},
    })
    if _approved_context(shot_id, session, for_prompt=True) != (shot, scene):
        raise ConflictError("The approved shot changed during generation. Try again.")
    return StoryboardPrompt(shot_id=shot_id, **prompt.model_dump())


async def generate_image(shot_id: int, prompt: StoryboardPromptText, session: Session) -> bytes:
    before = _approved_context(shot_id, session)
    session.rollback()
    image = await storyboard_image.generate_image(prompt)
    if _approved_context(shot_id, session) != before:
        raise ConflictError("The approved shot changed during generation. Try again.")
    return image
