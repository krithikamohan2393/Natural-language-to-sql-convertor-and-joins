import re
import requests

CLAUDE_API_URL = "https://api.anthropic.com/v1/messages"
CLAUDE_MODEL   = "claude-sonnet-4-20250514"

FORBIDDEN_KEYWORDS = ["drop", "delete", "insert", "update", "alter", "truncate", ";", "--"]


# ──────────────────────────────────────────────
# CLAUDE AI
# ──────────────────────────────────────────────

def ask_claude_sql(
    user_query: str,
    columns: list,
    table_name: str = "uploaded_data",
    sample_rows: str = None,
    api_key: str = None,
):
    schema = f"Table: {table_name}\nColumns: {', '.join(columns)}"
    if sample_rows:
        schema += f"\nSample rows:\n{sample_rows}"

    prompt = f"""You are an expert SQL assistant for SQLite.
Convert the natural language query to a valid SQLite SELECT query.

{schema}

Rules:
- Return ONLY the raw SQL statement. No explanation, no markdown, no backticks.
- Only SELECT statements are allowed.
- Use double quotes around column names that contain spaces or special characters.
- Table name: {table_name}

User query: {user_query}
SQL:"""

    headers = {
        "Content-Type": "application/json",
        "anthropic-version": "2023-06-01",
    }
    if api_key:
        headers["x-api-key"] = api_key

    try:
        resp = requests.post(
            CLAUDE_API_URL,
            headers=headers,
            json={
                "model": CLAUDE_MODEL,
                "max_tokens": 400,
                "messages": [{"role": "user", "content": prompt}],
            },
            timeout=20,
        )
        if resp.status_code == 200:
            sql = resp.json()["content"][0]["text"].strip()
            sql = re.sub(r"```sql|```", "", sql).strip()
            return sql, None
        return None, f"API error {resp.status_code}: {resp.text[:200]}"
    except Exception as e:
        return None, str(e)


# ──────────────────────────────────────────────
# REGEX FALLBACK
# ──────────────────────────────────────────────

def _build_col_map(columns: list) -> dict:
    m = {}
    for c in columns:
        m[c.lower()] = c
        for token in re.findall(r'[A-Z]?[a-z]+|[A-Z]+(?=[A-Z]|$)|\d+', c):
            m[token.lower()] = c
    return m


def _find_cols(q: str, col_map: dict) -> list:
    found = []
    for key in sorted(col_map, key=len, reverse=True):
        if key in q and col_map[key] not in found:
            found.append(col_map[key])
    return found


def regex_to_sql(user_query: str, columns: list, numeric_cols: list, table: str = "uploaded_data"):
    q = user_query.lower().strip()

    # Security check
    if any(w in q for w in FORBIDDEN_KEYWORDS):
        return None, "blocked"

    col_map = _build_col_map(columns)

    # Aggregate shortcuts
    if re.search(r'\bcount\b', q):
        return f"SELECT COUNT(*) AS total FROM {table}", None

    if re.search(r'\baverage\b|\bavg\b', q):
        candidates = [c for c in _find_cols(q, col_map) if c in numeric_cols]
        col = candidates[0] if candidates else (numeric_cols[0] if numeric_cols else None)
        if col:
            return f'SELECT AVG("{col}") AS avg_{col} FROM {table}', None

    if re.search(r'\bmax(imum)?\b|\bhighest\b', q):
        candidates = [c for c in _find_cols(q, col_map) if c in numeric_cols]
        col = candidates[0] if candidates else (numeric_cols[0] if numeric_cols else None)
        if col:
            return f'SELECT MAX("{col}") AS max_{col} FROM {table}', None

    if re.search(r'\bmin(imum)?\b|\blowest\b', q):
        candidates = [c for c in _find_cols(q, col_map) if c in numeric_cols]
        col = candidates[0] if candidates else (numeric_cols[0] if numeric_cols else None)
        if col:
            return f'SELECT MIN("{col}") AS min_{col} FROM {table}', None

    if re.search(r'\bsum\b|\btotal\b', q):
        candidates = [c for c in _find_cols(q, col_map) if c in numeric_cols]
        col = candidates[0] if candidates else (numeric_cols[0] if numeric_cols else None)
        if col:
            return f'SELECT SUM("{col}") AS sum_{col} FROM {table}', None

    if re.search(r'\bdistinct\b|\bunique\b', q):
        found = _find_cols(q, col_map)
        col = f'"{found[0]}"' if found else "*"
        return f"SELECT DISTINCT {col} FROM {table}", None

    # General SELECT
    found = _find_cols(q, col_map)
    select = ", ".join(f'"{c}"' for c in found) if found and "all" not in q else "*"

    where_clause, where_params = "", []

    # Numeric condition  e.g. marks > 80
    nm = re.search(r'(\w+)\s*(>=|<=|>|<|=)\s*(\d+)', q)
    if nm:
        mc = col_map.get(nm.group(1))
        if mc:
            where_clause = f'WHERE "{mc}" {nm.group(2)} {nm.group(3)}'

    # WHERE col = value
    if not where_clause:
        tm = re.search(r'where\s+(\w+)\s+(?:=|is)\s+([^\s]+)', q)
        if tm:
            mc = col_map.get(tm.group(1))
            if mc:
                where_clause = f'WHERE "{mc}" = \'{tm.group(2)}\''

    # LIKE
    if not where_clause:
        lk = re.search(r'(\w+)\s+like\s+([^\s]+)', q)
        if lk:
            mc = col_map.get(lk.group(1))
            if mc:
                where_clause = f'WHERE "{mc}" LIKE \'{lk.group(2)}%\''

    # ORDER BY
    order_clause = ""
    om = re.search(r'order\s+by\s+(\w+)', q)
    if om:
        mc = col_map.get(om.group(1), om.group(1))
        direction = "DESC" if re.search(r'\bdesc\b', q) else "ASC"
        order_clause = f'ORDER BY "{mc}" {direction}'

    # LIMIT
    limit_clause = ""
    li = re.search(r'(?:top|first|limit)\s+(\d+)', q)
    if li:
        limit_clause = f"LIMIT {li.group(1)}"

    parts = [f"SELECT {select} FROM {table}"]
    if where_clause:
        parts.append(where_clause)
    if order_clause:
        parts.append(order_clause)
    if limit_clause:
        parts.append(limit_clause)

    return " ".join(parts), None