from __future__ import annotations

import json
import logging
import re
import uuid
import zipfile
from datetime import date
from io import BytesIO
from pathlib import Path
from typing import Any, Dict, Optional, List, Iterator, Tuple

import pandas as pd
import streamlit as st

# -----------------------------
# Import your compiled LangGraph app
# -----------------------------
from blog_agent.config import IMAGE_MODEL, TEXT_MODEL
from blog_agent.graph import app
from blog_agent.logging_setup import LOG_FILE, run_log, setup_logging
from blog_agent.storage import list_blogs, load_blog, save_details

setup_logging()
logger = logging.getLogger("blog_agent.frontend")


# -----------------------------
# Helpers
# -----------------------------
def safe_slug(title: str) -> str:
    s = title.strip().lower()
    s = re.sub(r"[^a-z0-9 _-]+", "", s)
    s = re.sub(r"\s+", "_", s).strip("_")
    return s or "blog"


def bundle_zip(md_text: str, md_filename: str, images_dir: Path) -> bytes:
    buf = BytesIO()
    with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as z:
        z.writestr(md_filename, md_text.encode("utf-8"))

        if images_dir.is_dir():
            for p in images_dir.rglob("*"):
                if p.is_file():
                    z.write(p, arcname=str(Path("images") / p.relative_to(images_dir)))
    return buf.getvalue()


def images_zip(images_dir: Path) -> Optional[bytes]:
    if not images_dir.is_dir():
        return None
    buf = BytesIO()
    with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as z:
        for p in images_dir.rglob("*"):
            if p.is_file():
                z.write(p, arcname=str(Path("images") / p.relative_to(images_dir)))
    return buf.getvalue()


def run_config(inputs: Dict[str, Any]) -> Dict[str, Any]:
    """Names and labels the run so it is easy to find in LangSmith."""
    return {
        "run_id": uuid.uuid4(),
        "run_name": f"blog: {inputs['topic'][:60]}",
        "tags": ["blog-writer", "streamlit"],
        "metadata": {
            "topic": inputs["topic"],
            "as_of": inputs["as_of"],
            "text_model": TEXT_MODEL,
            "image_model": IMAGE_MODEL,
        },
    }


def stream_graph(graph_app, inputs: Dict[str, Any]) -> Iterator[Tuple[str, Any]]:
    """
    Runs the graph ONCE.
    Yields ("updates", {node: changes}), ("values", full_state) and finally ("final", full_state).
    """
    config = run_config(inputs)
    logger.info("Run %s started", config["run_id"])
    final_state: Dict[str, Any] = {}
    for namespace, mode, payload in graph_app.stream(
        inputs, config, stream_mode=["updates", "values"], subgraphs=True
    ):
        if mode == "values":
            if namespace:  # state inside the reducer subgraph, not the main graph
                continue
            final_state = payload
        yield (mode, payload)
    logger.info("Run %s done", config["run_id"])
    yield ("final", final_state)


# -----------------------------
# Markdown renderer that supports local images
# -----------------------------
_MD_IMG_RE = re.compile(r"!\[(?P<alt>[^\]]*)\]\((?P<src>[^)]+)\)")
_CAPTION_LINE_RE = re.compile(r"^\*(?P<cap>.+)\*$")


def _resolve_image_path(src: str, base_dir: Path) -> Path:
    src = src.strip().lstrip("./")
    return (base_dir / src).resolve()


def render_markdown_with_local_images(md: str, base_dir: Path):
    matches = list(_MD_IMG_RE.finditer(md))
    if not matches:
        st.markdown(md, unsafe_allow_html=False)
        return

    parts: List[Tuple[str, str]] = []
    last = 0
    for m in matches:
        before = md[last : m.start()]
        if before:
            parts.append(("md", before))

        alt = (m.group("alt") or "").strip()
        src = (m.group("src") or "").strip()
        parts.append(("img", f"{alt}|||{src}"))
        last = m.end()

    tail = md[last:]
    if tail:
        parts.append(("md", tail))

    i = 0
    while i < len(parts):
        kind, payload = parts[i]

        if kind == "md":
            st.markdown(payload, unsafe_allow_html=False)
            i += 1
            continue

        alt, src = payload.split("|||", 1)

        caption = None
        if i + 1 < len(parts) and parts[i + 1][0] == "md":
            nxt = parts[i + 1][1].lstrip()
            if nxt.strip():
                first_line = nxt.splitlines()[0].strip()
                mcap = _CAPTION_LINE_RE.match(first_line)
                if mcap:
                    caption = mcap.group("cap").strip()
                    rest = "\n".join(nxt.splitlines()[1:])
                    parts[i + 1] = ("md", rest)

        if src.startswith("http://") or src.startswith("https://"):
            st.image(src, caption=caption or (alt or None), width="stretch")
        else:
            img_path = _resolve_image_path(src, base_dir)
            if img_path.exists():
                st.image(str(img_path), caption=caption or (alt or None), width="stretch")
            else:
                st.warning(f"Image not found: `{src}` (looked for `{img_path}`)")

        i += 1


# -----------------------------
# Past blogs helpers (saving and loading live in blog_agent/storage.py)
# -----------------------------
def extract_title_from_md(md: str, fallback: str) -> str:
    """
    Use first '# ' heading as title if present.
    """
    for line in md.splitlines():
        if line.startswith("# "):
            t = line[2:].strip()
            return t or fallback
    return fallback


# -----------------------------
# Fallbacks for blogs saved without details
# -----------------------------
def outline_from_md(md: str) -> List[Dict[str, Any]]:
    """Section names and word counts, for blogs saved without a plan."""
    rows: List[Dict[str, Any]] = []
    in_code = False
    for line in md.splitlines():
        if line.lstrip().startswith("```"):
            in_code = not in_code
        if not in_code and line.startswith("## "):
            rows.append({"section": line[3:].strip(), "words": 0})
        elif rows:
            rows[-1]["words"] += len(line.split())
    return rows


def links_from_md(md: str) -> List[Dict[str, str]]:
    found = re.findall(r"(?<!!)\[([^\]]+)\]\((https?://[^)\s]+)\)", md)
    return [{"text": text, "url": url} for url, text in {u: s for s, u in found}.items()]


def log_file_tail(lines: int = 200) -> str:
    if not LOG_FILE.exists():
        return ""
    return "\n".join(LOG_FILE.read_text(encoding="utf-8", errors="replace").splitlines()[-lines:])


# -----------------------------
# Streamlit UI
# -----------------------------
st.set_page_config(page_title="LangGraph Blog Writer", layout="wide")

st.title("Blog Writing Agent")

with st.sidebar:
    st.header("Generate New Blog")
    topic = st.text_area(
        "Topic",
        height=120,
    )
    as_of = st.date_input("As-of date", value=date.today())
    run_btn = st.button("🚀 Generate Blog", type="primary")

    # ✅ NEW: Past blogs list (keeps everything else intact)
    st.divider()
    st.subheader("Past blogs")

    past_files = list_blogs()
    if not past_files:
        st.caption("No saved blogs yet.")
        selected_md_file = None
    else:
        # Build labels from file name + (optional) parsed title
        options: List[str] = []
        file_by_label: Dict[str, Path] = {}
        for p in past_files[:50]:
            try:
                md_text = p.read_text(encoding="utf-8", errors="replace")
                title = extract_title_from_md(md_text, p.stem)
            except Exception:
                title = p.stem
            label = f"{title}  ·  {p.parent.name or p.name}"
            options.append(label)
            file_by_label[label] = p

        selected_label = st.radio(
            "Select a blog to load",
            options=options,
            index=0,
            label_visibility="collapsed",
        )
        selected_md_file = file_by_label.get(selected_label)

        if st.button("📂 Load selected blog"):
            if selected_md_file:
                st.session_state["last_out"] = load_blog(selected_md_file)
                md_text = st.session_state["last_out"]["final"]
                # also update the topic input to the title (best-effort) without changing UI
                st.session_state["topic_prefill"] = extract_title_from_md(md_text, selected_md_file.stem)

    

# Keep your topic input as-is; optionally prefill for next run after loading a blog
if "topic_prefill" in st.session_state and isinstance(st.session_state["topic_prefill"], str):
    # Do not mutate widgets; just keep as a hint.
    pass

# Storage for latest run
if "last_out" not in st.session_state:
    st.session_state["last_out"] = None

# Layout
tab_plan, tab_evidence, tab_preview, tab_images, tab_logs = st.tabs(
    ["🧩 Plan", "🔎 Evidence", "📝 Markdown Preview", "🖼️ Images", "🧾 Logs"]
)

logs: List[str] = []


def log(msg: str):
    logs.append(msg)


if run_btn:
    if not topic.strip():
        st.warning("Please enter a topic.")
        st.stop()

    inputs: Dict[str, Any] = {
        "topic": topic.strip(),
        "mode": "",
        "needs_research": False,
        "queries": [],
        "evidence": [],
        "plan": None,
        "as_of": as_of.isoformat(),
        "recency_days": 7,
        "sections": [],
        "merged_md": "",
        "md_with_placeholders": "",
        "image_specs": [],
        "final": "",
    }

    status = st.status("Running graph…", expanded=True)
    progress_area = st.empty()

    last_node = None

    with run_log(inputs["topic"]) as run:
        try:
            for kind, payload in stream_graph(app, inputs):
                if kind == "updates":
                    node_name = next(iter(payload), None)
                    if node_name and node_name != last_node:
                        status.write(f"➡️ Node: `{node_name}`")
                        last_node = node_name
                    if node_name:
                        changed = ", ".join(payload[node_name] or {}) or "nothing"
                        logger.info("Finished %s, updated: %s", node_name, changed)
                    log(f"[{kind}] {json.dumps(payload, default=str)[:1200]}")

                elif kind == "values":
                    plan = payload.get("plan")
                    progress_area.json(
                        {
                            "mode": payload.get("mode"),
                            "needs_research": payload.get("needs_research"),
                            "queries": (payload.get("queries") or [])[:5],
                            "evidence_count": len(payload.get("evidence") or []),
                            "tasks": len(plan.tasks) if plan else None,
                            "images": len(payload.get("image_specs") or []),
                            "sections_done": len(payload.get("sections") or []),
                        }
                    )

                elif kind == "final":
                    log("[final] received final state")
                    st.session_state["last_out"] = {**payload, "logs": list(logs)}
                    if payload.get("output_dir"):
                        save_details(Path(payload["output_dir"]), payload, logs)
                    run["output_dir"] = payload.get("output_dir")
                    status.update(label="✅ Done", state="complete", expanded=False)
        except Exception as e:
            logger.exception("Run failed")
            status.update(label="❌ Failed", state="error")
            st.error(f"Generation failed: {e}")
            log(f"[error] {e}")

# Render last result (if any)
out = st.session_state.get("last_out")
if out:
    blog_dir = Path(out.get("output_dir") or ".")
    # --- Plan tab ---
    with tab_plan:
        st.subheader("Plan")
        plan_obj = out.get("plan")
        if not plan_obj:
            outline = outline_from_md(out.get("final") or "")
            if outline:
                st.caption("The full plan was not saved for this blog. This outline is read from the text.")
                st.dataframe(pd.DataFrame(outline), width="stretch", hide_index=True)
            else:
                st.info("No plan was saved for this blog.")
        else:
            if hasattr(plan_obj, "model_dump"):
                plan_dict = plan_obj.model_dump()
            elif isinstance(plan_obj, dict):
                plan_dict = plan_obj
            else:
                plan_dict = json.loads(json.dumps(plan_obj, default=str))

            st.write("**Title:**", plan_dict.get("blog_title"))
            cols = st.columns(3)
            cols[0].write("**Audience:** " + str(plan_dict.get("audience")))
            cols[1].write("**Tone:** " + str(plan_dict.get("tone")))
            cols[2].write("**Blog kind:** " + str(plan_dict.get("blog_kind", "")))

            tasks = plan_dict.get("tasks", [])
            if tasks:
                df = pd.DataFrame(
                    [
                        {
                            "id": t.get("id"),
                            "title": t.get("title"),
                            "target_words": t.get("target_words"),
                            "requires_research": t.get("requires_research"),
                            "requires_citations": t.get("requires_citations"),
                            "requires_code": t.get("requires_code"),
                            "tags": ", ".join(t.get("tags") or []),
                        }
                        for t in tasks
                    ]
                ).sort_values("id")
                st.dataframe(df, width="stretch", hide_index=True)

                with st.expander("Task details"):
                    st.json(tasks)

    # --- Evidence tab ---
    with tab_evidence:
        st.subheader("Evidence")
        evidence = out.get("evidence") or []
        if not evidence:
            links = links_from_md(out.get("final") or "")
            if links:
                st.caption("No saved evidence. These are the links found in the blog.")
                st.dataframe(pd.DataFrame(links), width="stretch", hide_index=True)
            else:
                st.info("No sources for this blog. Evergreen topics are written without web research.")
        else:
            rows = []
            for e in evidence:
                if hasattr(e, "model_dump"):
                    e = e.model_dump()
                rows.append(
                    {
                        "title": e.get("title"),
                        "published_at": e.get("published_at"),
                        "source": e.get("source"),
                        "url": e.get("url"),
                    }
                )
            st.dataframe(pd.DataFrame(rows), width="stretch", hide_index=True)

    # --- Preview tab ---
    with tab_preview:
        st.subheader("Markdown Preview")
        final_md = out.get("final") or ""
        if not final_md:
            st.warning("No final markdown found.")
        else:
            render_markdown_with_local_images(final_md, blog_dir)

            plan_obj = out.get("plan")
            if hasattr(plan_obj, "blog_title"):
                blog_title = plan_obj.blog_title
            elif isinstance(plan_obj, dict):
                blog_title = plan_obj.get("blog_title", "blog")
            else:
                # fallback: parse from markdown title
                blog_title = extract_title_from_md(final_md, "blog")

            md_filename = f"{safe_slug(blog_title)}.md"
            st.download_button(
                "⬇️ Download Markdown",
                data=final_md.encode("utf-8"),
                file_name=md_filename,
                mime="text/markdown",
            )

            bundle = bundle_zip(final_md, md_filename, blog_dir / "images")
            st.download_button(
                "📦 Download Bundle (MD + images)",
                data=bundle,
                file_name=f"{safe_slug(blog_title)}_bundle.zip",
                mime="application/zip",
            )

    # --- Images tab ---
    with tab_images:
        st.subheader("Images")
        specs = out.get("image_specs") or []
        images_dir = blog_dir / "images"

        if not specs and not images_dir.exists():
            st.info("No images generated for this blog.")
        else:
            if specs:
                st.write("**Image plan:**")
                st.json(specs)

            if images_dir.exists():
                files = [p for p in images_dir.iterdir() if p.is_file()]
                if not files:
                    st.warning("The images folder is empty.")
                else:
                    for p in sorted(files):
                        st.image(str(p), caption=p.name, width="stretch")

                z = images_zip(images_dir)
                if z:
                    st.download_button(
                        "⬇️ Download Images (zip)",
                        data=z,
                        file_name="images.zip",
                        mime="application/zip",
                    )

    # --- Logs tab ---
    with tab_logs:
        st.subheader("Logs")
        run_logs = out.get("logs") or []
        if run_logs:
            st.text_area("Event log", value="\n\n".join(run_logs[-80:]), height=520)
        else:
            tail = log_file_tail()
            if tail:
                st.caption(f"No event log was saved for this blog. Showing the latest lines of {LOG_FILE}.")
                st.code(tail, language="log", height=520)
            else:
                st.info("No logs yet. Generate a blog to see them here.")
else:
    st.info("Enter a topic and click **Generate Blog**.")