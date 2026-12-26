"""Generate storyboard prompts without writing to the shot plan."""

from sqlmodel import Session

from oneshot.ai import storyboard, storyboard_image
from oneshot.db_models import Scene, Shot
from oneshot.schemas import StoryboardPrompt, StoryboardPromptText
from oneshot.services.errors import ConflictError, NotFoundError


def _approved_context(shot_id: int, session: Session) -> tuple[dict, dict]:
    shot = session.get(Shot, shot_id)
    scene = session.get(Scene, shot.scene_id) if shot else None
    if shot is None or scene is None:
        raise NotFoundError(f"Shot {shot_id} not found")
    if shot.status != "approved":
        raise ConflictError("Approve this shot before generating a storyboard.")
    return shot.model_dump(), {
        "heading": scene.heading,
        "setting": scene.setting_override,
        "location": scene.main_location_override or scene.location,
    }


async def generate_prompt(shot_id: int, session: Session) -> StoryboardPrompt:
    shot, scene = _approved_context(shot_id, session)
    session.rollback()
    prompt = await storyboard.generate_prompt({
        **scene,
        **{field: shot[field] for field in (
            "shot_type", "camera_angle", "lens", "camera_movement", "is_establishing",
            "characters", "action", "visual_description", "continuity_notes", "director_notes",
        )},
    })
    if _approved_context(shot_id, session) != (shot, scene):
        raise ConflictError("The approved shot changed during generation. Try again.")
    return StoryboardPrompt(shot_id=shot_id, **prompt.model_dump())


async def generate_image(shot_id: int, prompt: StoryboardPromptText, session: Session) -> bytes:
    before = _approved_context(shot_id, session)
    session.rollback()
    image = await storyboard_image.generate_image(prompt)
    if _approved_context(shot_id, session) != before:
        raise ConflictError("The approved shot changed during generation. Try again.")
    return image
