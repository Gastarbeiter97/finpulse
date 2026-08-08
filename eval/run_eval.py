"""Cross-retrieval keyfiyyətini ölçür. İşə salma: docker compose exec api python -m eval.run_eval"""
import time

import yaml

from app.db import SessionLocal
from app.rag.retriever import cross_retrieve

QUESTIONS_PATH = "eval/questions.yaml"


def main():
    with open(QUESTIONS_PATH, encoding="utf-8") as f:
        questions = yaml.safe_load(f)

    db = SessionLocal()
    hits_reg = 0
    hits_proc = 0
    both_ok = 0
    latencies = []

    for q in questions:
        started = time.perf_counter()
        chunks = cross_retrieve(db, q["question"])
        latencies.append(int((time.perf_counter() - started) * 1000))

        titles = {c.document_title for c in chunks}

        collections = {c.collection for c in chunks}

        if q["expect_regulation"] in titles:
            hits_reg += 1

        if q["expect_procedure"] in titles:
            hits_proc += 1

        if len(collections) == 2:
            both_ok += 1

        print(f'{q["id"]:>2}  {len(collections)} koll.  {sorted(titles)}')

    db.close()

    n = len(questions)
    print("\n--- NƏTİCƏ ---")
    print(f"recall regulations : {hits_reg}/{n}")
    print(f"recall procedures  : {hits_proc}/{n}")
    print(f"both collections   : {both_ok}/{n}")
    print(f"avg latency        : {sum(latencies) // n} ms")


if __name__ == "__main__":
    main()