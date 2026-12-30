"""Sends logs to the console and to blog_agent.log."""
import logging
import os
import shutil
from contextlib import contextmanager
from datetime import datetime
from logging.handlers import RotatingFileHandler
from pathlib import Path

from .storage import slug

LOG_FILE = Path("logs") / "blog_agent.log"


def setup_logging() -> None:
    LOG_FILE.parent.mkdir(exist_ok=True)
    logging.basicConfig(
        level=os.getenv("LOG_LEVEL", "INFO").upper(),
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
        handlers=[logging.StreamHandler(), RotatingFileHandler(LOG_FILE, maxBytes=1_000_000, backupCount=3, encoding="utf-8")],
    )


@contextmanager
def run_log(topic: str):
    """Gives one run its own log file and marks its start and end."""
    LOG_FILE.parent.mkdir(exist_ok=True)
    path = LOG_FILE.parent / f"{datetime.now():%Y-%m-%d_%H%M%S}_{slug(topic)}.log"
    handler = logging.FileHandler(path, encoding="utf-8")
    handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s"))
    root = logging.getLogger()
    root.addHandler(handler)
    logger = logging.getLogger("blog_agent.run")
    logger.info("%s RUN STARTED: %s %s", "=" * 20, topic, "=" * 20)
    result = {"output_dir": None}
    try:
        yield result
    finally:
        status = "SUCCESS" if result["output_dir"] else "FAILED"
        logger.info("%s RUN ENDED (%s): %s %s", "=" * 20, status, topic, "=" * 20)
        root.removeHandler(handler)
        handler.close()
        if result["output_dir"]:
            shutil.move(path, Path(result["output_dir"]) / "run.log")