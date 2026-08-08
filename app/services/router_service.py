import time
from pathlib import Path

from sqlalchemy import text
from sqlalchemy.orm import Session

from app.rag.retriever import cross_retrieve
from app.services.llm import chat, _safe_json_parse
from app.services.sql_guard import UnsafeSQL, validate

PROMPTS = Path(__file__).parent.parent / "prompts"

def _classify(question: str) -> str:
    """Sualı təsnif edir. Xəta olsa UNKNOWN qaytarır."""
    try:
        result = chat([
            {"role": "system", "content": (PROMPTS / "router_v2.txt").read_text(encoding="utf-8")},
            {"role": "user", "content": question},
        ], json_mode=True)
        data = _safe_json_parse(result.text)
        route = data.get("route", "UNKNOWN")
        return route if route in ("SQL_QUERY", "DOC_QUERY") else "UNKNOWN"
    except Exception as e:
        print(f"[router] classify failed: {type(e).__name__}: {e}")
        return "UNKNOWN"

def _answer_with_sql(db: Session, question: str) -> tuple[str, str, list[dict]] | None:
    """SQL yolu. Uğursuz olsa None qaytarır → çağıran DOC_QUERY-yə keçir."""
    result = chat([
        {"role": "system", "content": (PROMPTS / "sql_gen_v1.txt").read_text(encoding="utf-8")},
        {"role": "user", "content": question},
    ])
    
    try:
        sql = validate(result.text)
        rows = [dict(r._mapping) for r in db.execute(text(sql)).all()]
    except Exception as e:
        print(f"[sql] failed: {type(e).__name__}: {e}")
        return None

    answer = "Bu şərtlərlə nəticə tapılmadı." if not rows else f"{len(rows)} sətir tapıldı."
    return answer, sql, rows


def _answer_with_docs(db: Session, question: str) -> tuple[str, list]:
    """RAG yolu."""
    chunks = cross_retrieve(db, question)
    context = "\n\n".join(f"[{i + 1}] {c.content}" for i, c in enumerate(chunks))
    result = chat([
        {"role": "system",
         "content": "Yalnız verilmiş çıxarışlara əsaslan. Azərbaycan dilində, 120 sözdən qısa cavab ver. Çıxarışda yoxdursa 'mənbələrdə tapılmadı' yaz."},
        {"role": "user", "content": f"SUAL: {question}\n\nÇIXARIŞLAR:\n{context}"},
    ])
    return result.text, chunks


def ask(db: Session, question: str) -> dict:
    started = time.perf_counter()
    route = _classify(question)

    if route == "SQL_QUERY":
        sql_result = _answer_with_sql(db, question)
        if sql_result is not None:
            answer, sql, rows = sql_result
            return {
                "route": "SQL_QUERY",
                "answer": answer,
                "sql": sql,
                "rows": rows,
                "sources": [],
                "latency_ms": int((time.perf_counter() - started) * 1000)
            }

    answer, chunks = _answer_with_docs(db, question)

    if route == "UNKNOWN":
        final_route = "FALLBACK"
        answer = "Sualı dəqiq başa düşmədim, sənədlərdən belə tapdım:\n\n" + answer
    else:
        final_route = "DOC_QUERY"

    return {
        "route": final_route,
        "answer": answer,
        "sql": None,
        "rows": None,
        "sources": chunks,
        "latency_ms": int((time.perf_counter() - started) * 1000),
    }