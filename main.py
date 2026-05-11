from __future__ import annotations

import logging
from pathlib import Path

from dotenv import load_dotenv


def configure_logging() -> None:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
    )


def load_environment() -> None:
    env_path = Path(__file__).resolve().with_name(".env")
    load_dotenv(dotenv_path=env_path, override=False)
    logging.getLogger(__name__).info("Environment loaded from %s", env_path)


if __name__ == "__main__":
    configure_logging()
    load_environment()
    from src.luojia_micro_vacation.ui.app import create_ui

    logging.getLogger(__name__).info("Launching Gradio local validation UI.")
    create_ui().launch(share=False, show_error=True)
