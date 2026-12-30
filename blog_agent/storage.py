"""
Where generated files live. Every blog gets its own folder:

    outputs/2026-12-23_020200_my_title/
        my_title.md
        details.json
        images/
"""
from __future__ import annotations

import json
import os
import re
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional

OUTPUT_DIR = Path(os.getenv("OUTPUT_DIR", "outputs"))
DETAILS_FILE = "details.json"


def slug(title: str) -> str:
    s = title.strip().lower()
    s = re.sub(r"[^a-z0-9 _-]+", "", s)
    s = re.sub(r"\s+", "_", s).strip("_")
    return s[:60] or "blog"  # short names avoid Windows path limits


def new_blog_dir(title: str) -> Path:
    base = f"{datetime.now():%Y-%m-%d_%H%M%S}_{slug(title)}"
    folder, n = OUTPUT_DIR / base, 2
    while folder.exists():
        folder, n = OUTPUT_DIR / f"{base}_{n}", n + 1
    folder.mkdir(parents=True)
    return folder


def _plain(obj: Any) -> Any:
    return obj.model_dump() if hasattr(obj, "model_dump") else obj


def save_details(folder: Path, data: Dict[str, Any], logs: Optional[List[str]] = None) -> None:
    details = {
        "plan": _plain(data.get("plan")),
        "evidence": [_plain(e) for e in data.get("evidence") or []],
        "image_specs": data.get("image_specs") or [],
        "logs": logs or [],
    }
    (folder / DETAILS_FILE).write_text(json.dumps(details, indent=2, default=str), encoding="utf-8")


def load_blog(md_path: Path) -> Dict[str, Any]:
    """Loads a blog and whatever details were saved with it."""
    details_path = md_path.parent / DETAILS_FILE
    if md_path.parent == Path("."):  # blogs saved before the outputs folder
        details_path = md_path.with_suffix(".json")
    try:
        details = json.loads(details_path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        details = {}
    return {
        "plan": details.get("plan"),
        "evidence": details.get("evidence", []),
        "image_specs": details.get("image_specs", []),
        "logs": details.get("logs", []),
        "final": md_path.read_text(encoding="utf-8", errors="replace"),
        "output_dir": str(md_path.parent),
    }


def list_blogs() -> List[Path]:
    """Newest first. Includes older blogs still in the project folder."""
    old = [p for p in Path(".").glob("*.md") if p.name.lower() != "readme.md"]
    files = [*OUTPUT_DIR.glob("*/*.md"), *old]
    return sorted(files, key=lambda p: p.stat().st_mtime, reverse=True)