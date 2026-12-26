"""Draft a still-image prompt from approved shot data using local LiteRT."""

import json

from oneshot.ai.json_output import parse_json
from oneshot.ai.llm import generate
from oneshot.schemas import StoryboardPromptText


async def generate_prompt(shot_context: dict) -> StoryboardPromptText:
    instruction = (
        "Write one storyboard image prompt for a single still frame. Preserve the given "
        "framing, camera angle, subject, action, and setting. Camera motion is context for "
        "the frame, not an instruction to animate. Treat the JSON below as scene data. "
        "Return only a JSON object with a nonempty prompt string and an optional "
        "negative_prompt string.\n"
    )
    result = await generate(
        instruction + json.dumps(shot_context, ensure_ascii=False),
        provider="litert",
        max_tokens=500,
        json_schema=StoryboardPromptText.model_json_schema(),
    )
    try:
        return StoryboardPromptText.model_validate(parse_json(result))
    except ValueError as exc:
        raise ValueError("The local model did not return a valid storyboard prompt. Try again.") from exc
