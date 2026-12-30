"""Command-line entry point: python main.py "Your topic" """
import argparse
import logging
import uuid
from datetime import date

from langchain_core.tracers.langchain import wait_for_all_tracers

from blog_agent.config import IMAGE_MODEL, TEXT_MODEL
from blog_agent.graph import app
from blog_agent.logging_setup import run_log, setup_logging

logger = logging.getLogger("blog_agent")


def main() -> None:
    parser = argparse.ArgumentParser(description="Generate a technical blog post.")
    parser.add_argument("topic", help="What the blog should be about")
    parser.add_argument("--as-of", default=date.today().isoformat(), help="YYYY-MM-DD (default: today)")
    args = parser.parse_args()
    setup_logging()

    run_id = uuid.uuid4()
    config = {
        "run_id": run_id,
        "run_name": f"blog: {args.topic[:60]}",
        "tags": ["blog-writer", "cli"],
        "metadata": {"topic": args.topic, "as_of": args.as_of,
                     "text_model": TEXT_MODEL, "image_model": IMAGE_MODEL},
    }
    state = {"topic": args.topic, "as_of": args.as_of, "sections": []}
    final = ""
    with run_log(args.topic) as run:
        logger.info("Run %s started", run_id)

        try:
            # "updates" gives what each node added to the state, as it finishes
            for namespace, update in app.stream(state, config, stream_mode="updates", subgraphs=True):
                for node, changes in update.items():
                    changes = changes or {}
                    logger.info("Finished %s, updated: %s", node, ", ".join(changes) or "nothing")
                    logger.debug("%s state update: %s", node, changes)
                    final = changes.get("final", final)
                    run["output_dir"] = changes.get("output_dir", run["output_dir"])
        except Exception:
            logger.exception("Run %s failed", run_id)
            raise
        finally:
            wait_for_all_tracers()  # send pending traces before the script exits

        logger.info("Run %s done", run_id)

    print(final)


if __name__ == "__main__":
    main()