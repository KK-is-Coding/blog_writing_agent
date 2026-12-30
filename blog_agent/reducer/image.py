"""Plans images, generates them and writes the final Markdown file."""
from __future__ import annotations

import logging
import os
from pathlib import Path

from langchain_core.messages import SystemMessage, HumanMessage

from ..config import llm
from ..prompts import DECIDE_IMAGES_SYSTEM
from ..schemas import GlobalImagePlan
from ..state import State
from ..storage import new_blog_dir, save_details, slug
from ..tools.gemini_image import _gemini_generate_image_bytes


logger = logging.getLogger(__name__)


def decide_images(state: State) -> dict:
    if os.getenv("ENABLE_IMAGES", "true").lower() == "false":
        return {"md_with_placeholders": state["merged_md"], "image_specs": []}

    planner = llm.with_structured_output(GlobalImagePlan)
    merged_md = state["merged_md"]
    plan = state["plan"]
    assert plan is not None

    image_plan = planner.invoke(
        [
            SystemMessage(content=DECIDE_IMAGES_SYSTEM),
            HumanMessage(
                content=(
                    f"Blog kind: {plan.blog_kind}\n"
                    f"Topic: {state['topic']}\n\n"
                    "Insert placeholders + propose image prompts.\n\n"
                    f"{merged_md}"
                )
            ),
        ]
    )

    return {
        "md_with_placeholders": image_plan.md_with_placeholders,
        "image_specs": [img.model_dump() for img in image_plan.images],
    }


def generate_and_place_images(state: State) -> dict:
    plan = state["plan"]
    assert plan is not None

    md = state.get("md_with_placeholders") or state["merged_md"]
    image_specs = state.get("image_specs", []) or []
    folder = new_blog_dir(plan.blog_title)

    for spec in image_specs:
        placeholder = spec["placeholder"]
        filename = Path(spec["filename"]).name  # drop any folder the model added
        out_path = folder / "images" / filename

        try:
            img_bytes = _gemini_generate_image_bytes(spec["prompt"])
            out_path.parent.mkdir(exist_ok=True)
            out_path.write_bytes(img_bytes)
        except Exception as e:
            logger.exception("Image generation failed: %s", filename)
            # graceful fallback: keep doc usable
            prompt_block = (
                f"> **[IMAGE GENERATION FAILED]** {spec.get('caption','')}\n>\n"
                f"> **Alt:** {spec.get('alt','')}\n>\n"
                f"> **Prompt:** {spec.get('prompt','')}\n>\n"
                f"> **Error:** {e}\n"
            )
            md = md.replace(placeholder, prompt_block)
            continue

        # relative to the .md file, so the folder can be moved or zipped
        img_md = f"![{spec['alt']}](images/{filename})\n*{spec['caption']}*"
        md = md.replace(placeholder, img_md)

    (folder / f"{slug(plan.blog_title)}.md").write_text(md, encoding="utf-8")
    save_details(folder, {**state, "image_specs": image_specs})
    logger.info("Saved to %s", folder)
    return {"final": md, "output_dir": str(folder)}