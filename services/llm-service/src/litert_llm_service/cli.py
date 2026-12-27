import argparse
import logging
import sys

from litert_llm_service.core.config import get_settings
from litert_llm_service.core.logging import configure_logging
from litert_llm_service.services.litert_engine import LiteRTEngine
from litert_llm_service.services.llm_service import LLMService

logger = logging.getLogger(__name__)


def main(argv: list[str] | None = None) -> int:
    configure_logging()
    parser = argparse.ArgumentParser(
        prog="litert-llm-service",
        description=(
            "Generate a completion from the local Gemma 4 E2B LiteRT model."
        ),
    )
    parser.add_argument("prompt", nargs="?", help="prompt to complete")
    parser.add_argument(
        "--max-tokens",
        type=int,
        default=None,
        help="maximum number of tokens to generate (default: model setting)",
    )
    args = parser.parse_args(argv)

    if not args.prompt:
        parser.print_help(sys.stderr)
        return 2

    settings = get_settings()
    try:
        engine = LiteRTEngine(
            settings.model_path,
            num_threads=settings.num_threads,
            temperature=settings.temperature,
            top_k=settings.top_k,
            top_p=settings.top_p,
        )
        service = LLMService(
            engine,
            max_new_tokens=(
                settings.max_new_tokens if args.max_tokens is None else args.max_tokens
            ),
        )
    except Exception:
        logger.exception("failed to load model")
        return 1

    try:
        text = service.generate(prompt=args.prompt)
        print(f"Model: {settings.model_name}")
        print("Prompt:", args.prompt)
        print("Completion:")
        print(text)
    except Exception:
        logger.exception("generation failed")
        return 1
    finally:
        service.engine.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())