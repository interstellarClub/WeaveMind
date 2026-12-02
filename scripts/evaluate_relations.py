#!/usr/bin/env python3
import argparse
import json
from pathlib import Path

from app.services.embedding_service import cosine_similarity, embed_text, tokenize


def lexical_score(left: str, right: str) -> float:
    left_terms = set(tokenize(left))
    right_terms = set(tokenize(right))
    if not left_terms or not right_terms:
        return 0.0
    return len(left_terms & right_terms) / len(left_terms | right_terms)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--cases",
        type=Path,
        default=Path("docs/evaluation-cases.json"),
    )
    args = parser.parse_args()
    dataset = json.loads(args.cases.read_text(encoding="utf-8"))
    documents = dataset["documents"]
    correct = 0
    for query in dataset["queries"]:
        query_vector = embed_text(query["text"])
        ranked = sorted(
            documents,
            key=lambda document: max(
                lexical_score(query["text"], document["text"]),
                (cosine_similarity(query_vector, embed_text(document["text"])) + 1) / 2,
            ),
            reverse=True,
        )
        predicted = ranked[0]["id"]
        correct += int(predicted == query["expected"])
        print(
            f"{query['text']} -> {predicted} "
            f"({'ok' if predicted == query['expected'] else 'miss'})"
        )
    total = len(dataset["queries"])
    print(f"Recall@1: {correct}/{total} = {correct / total:.0%}")


if __name__ == "__main__":
    main()

