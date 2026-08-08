import re

FORBIDDEN = re.compile(
    r"\b(insert|update|delete|drop|alter|create|truncate|grant|revoke|copy)\b",
    re.IGNORECASE,
)

MAX_ROWS = 200

class UnsafeSQL(Exception):
    """SQL təhlükəsizlik yoxlamasından keçmədi."""

def validate(sql: str) -> str:
    """SQL-i yoxlayır və təmizlənmiş versiyasını qaytarır."""
    if "```" in sql:
        sql = sql.split("```")[1]
        if sql.lower().startswith("sql"):
            sql = sql[3:]
            
    cleaned = sql.strip().rstrip(";").strip()

    if not cleaned.lower().startswith("select"):
        raise UnsafeSQL("Only SELECT is allowed")

    if FORBIDDEN.search(cleaned):
        raise UnsafeSQL("Forbidden keyword detected")

    if ";" in cleaned:
        raise UnsafeSQL("Multiple statements are not allowed")

    if "limit" not in cleaned.lower():
        cleaned = f"{cleaned} LIMIT {MAX_ROWS}"

    return cleaned