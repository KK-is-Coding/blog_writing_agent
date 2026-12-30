"""Scores the agent on a few topics in LangSmith: python evaluate.py"""
from datetime import date

from langsmith import Client
from pydantic import BaseModel, Field

from blog_agent.config import llm
from blog_agent.graph import app
from blog_agent.logging_setup import setup_logging

DATASET = "blog-writer-topics"
TOPICS = ["How self-attention works", "REST vs GraphQL"]


class Grade(BaseModel):
    score: int = Field(..., ge=1, le=5)
    reason: str


def target(inputs: dict) -> dict:
    out = app.invoke({"topic": inputs["topic"], "as_of": date.today().isoformat(), "sections": []})
    return {"final": out["final"]}


def quality(inputs: dict, outputs: dict) -> dict:
    grade = llm.with_structured_output(Grade).invoke(
        f"Rate this blog from 1 to 5 for accuracy, clarity and staying on the topic "
        f"'{inputs['topic']}'.\n\n{outputs['final']}"
    )
    return {"key": "quality", "score": grade.score, "comment": grade.reason}


def images_ok(outputs: dict) -> dict:
    return {"key": "images_ok", "score": int("IMAGE GENERATION FAILED" not in outputs["final"])}


def main() -> None:
    setup_logging()
    client = Client()
    if not client.has_dataset(dataset_name=DATASET):
        dataset = client.create_dataset(DATASET)
        client.create_examples(dataset_id=dataset.id, examples=[{"inputs": {"topic": t}} for t in TOPICS])
    client.evaluate(target, data=DATASET, evaluators=[quality, images_ok],
                    experiment_prefix="blog-writer", max_concurrency=1)


if __name__ == "__main__":
    main()