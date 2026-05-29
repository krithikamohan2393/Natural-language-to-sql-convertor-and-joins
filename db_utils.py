import sqlite3
import hashlib
import time
from datetime import datetime

DB_NAME = "students.db"


def get_conn():
    return sqlite3.connect(DB_NAME, check_same_thread=False)


def hash_password(pw: str) -> str:
    return hashlib.sha256(pw.encode()).hexdigest()


# ──────────────────────────────────────────────
# SCHEMA / SETUP
# ──────────────────────────────────────────────

def create_tables():
    conn = get_conn()
    cur = conn.cursor()

    cur.execute("""
        CREATE TABLE IF NOT EXISTS users (
            id               INTEGER PRIMARY KEY AUTOINCREMENT,
            username         TEXT UNIQUE,
            password         TEXT,
            role             TEXT DEFAULT 'user',
            failed_attempts  INTEGER DEFAULT 0,
            locked_until     REAL DEFAULT 0
        )
    """)

    cur.execute("""
        CREATE TABLE IF NOT EXISTS activity_log (
            id            INTEGER PRIMARY KEY AUTOINCREMENT,
            username      TEXT,
            query         TEXT,
            sql_generated TEXT,
            timestamp     TEXT
        )
    """)

    cur.execute("""
        CREATE TABLE IF NOT EXISTS saved_queries (
            id        INTEGER PRIMARY KEY AUTOINCREMENT,
            username  TEXT,
            label     TEXT,
            nl_query  TEXT,
            sql_query TEXT,
            created   TEXT
        )
    """)

    conn.commit()

    # Live migrations ─ add columns if missing
    existing = [r[1] for r in cur.execute("PRAGMA table_info(users)").fetchall()]
    for col, defn in [
        ("role",            "TEXT DEFAULT 'user'"),
        ("failed_attempts", "INTEGER DEFAULT 0"),
        ("locked_until",    "REAL DEFAULT 0"),
    ]:
        if col not in existing:
            cur.execute(f"ALTER TABLE users ADD COLUMN {col} {defn}")
    conn.commit()

    # Seed default admin
    cur.execute("SELECT COUNT(*) FROM users WHERE username='admin'")
    if cur.fetchone()[0] == 0:
        cur.execute(
            "INSERT INTO users (username, password, role) VALUES (?,?,?)",
            ("admin", hash_password("Admin@123"), "admin"),
        )
    else:
        cur.execute("UPDATE users SET role='admin' WHERE username='admin'")
    conn.commit()
    conn.close()


# ──────────────────────────────────────────────
# USER AUTH
# ──────────────────────────────────────────────

def username_exists(username: str) -> bool:
    conn = get_conn()
    count = conn.execute("SELECT COUNT(*) FROM users WHERE username=?", (username,)).fetchone()[0]
    conn.close()
    return count > 0


def register_user(username: str, password: str) -> bool:
    conn = get_conn()
    try:
        conn.execute(
            "INSERT INTO users (username, password, role) VALUES (?,?,?)",
            (username, hash_password(password), "user"),
        )
        conn.commit()
        conn.close()
        return True
    except Exception:
        conn.close()
        return False


def login_user(username: str, password: str):
    conn = get_conn()
    cur = conn.cursor()
    hashed = hash_password(password)
    cur.execute(
        "SELECT * FROM users WHERE username=? AND (password=? OR password=?)",
        (username, hashed, password),
    )
    row = cur.fetchone()
    if row:
        cur.execute(
            "UPDATE users SET password=? WHERE username=? AND password!=?",
            (hashed, username, hashed),
        )
        conn.commit()
    conn.close()
    return row


def get_user_role(username: str) -> str:
    conn = get_conn()
    row = conn.execute("SELECT role FROM users WHERE username=?", (username,)).fetchone()
    conn.close()
    return row[0] if row else "user"


def check_rate_limit(username: str):
    conn = get_conn()
    row = conn.execute(
        "SELECT locked_until, failed_attempts FROM users WHERE username=?", (username,)
    ).fetchone()
    conn.close()
    if not row:
        return True, 0
    locked_until, _ = row
    if locked_until and time.time() < locked_until:
        return False, int(locked_until - time.time())
    return True, 0


def record_failed_attempt(username: str):
    conn = get_conn()
    row = conn.execute(
        "SELECT failed_attempts FROM users WHERE username=?", (username,)
    ).fetchone()
    if not row:
        conn.close()
        return
    attempts = (row[0] or 0) + 1
    locked_until = (time.time() + 300) if attempts >= 5 else 0
    conn.execute(
        "UPDATE users SET failed_attempts=?, locked_until=? WHERE username=?",
        (attempts, locked_until, username),
    )
    conn.commit()
    conn.close()


def reset_failed_attempts(username: str):
    conn = get_conn()
    conn.execute(
        "UPDATE users SET failed_attempts=0, locked_until=0 WHERE username=?", (username,)
    )
    conn.commit()
    conn.close()


def change_password(username: str, old_pw: str, new_pw: str):
    from auth_utils import valid_password

    conn = get_conn()
    row = conn.execute("SELECT password FROM users WHERE username=?", (username,)).fetchone()
    if not row:
        conn.close()
        return False, "User not found."
    if row[0] not in [hash_password(old_pw), old_pw]:
        conn.close()
        return False, "Current password is incorrect."
    ok, msg = valid_password(new_pw)
    if not ok:
        conn.close()
        return False, msg
    conn.execute(
        "UPDATE users SET password=? WHERE username=?", (hash_password(new_pw), username)
    )
    conn.commit()
    conn.close()
    return True, "Password changed successfully!"


# ──────────────────────────────────────────────
# ACTIVITY LOG
# ──────────────────────────────────────────────

def log_activity(username: str, query: str, sql: str):
    conn = get_conn()
    conn.execute(
        "INSERT INTO activity_log (username, query, sql_generated, timestamp) VALUES (?,?,?,?)",
        (username, query, sql, datetime.now().strftime("%Y-%m-%d %H:%M:%S")),
    )
    conn.commit()
    conn.close()


def get_activity_log(username: str, limit: int = 30):
    import pandas as pd
    conn = get_conn()
    df = pd.read_sql_query(
        "SELECT query, sql_generated, timestamp FROM activity_log "
        "WHERE username=? ORDER BY id DESC LIMIT ?",
        conn,
        params=[username, limit],
    )
    conn.close()
    return df


def get_all_activity_log():
    import pandas as pd
    conn = get_conn()
    df = pd.read_sql_query(
        "SELECT username, query, sql_generated, timestamp FROM activity_log ORDER BY id DESC",
        conn,
    )
    conn.close()
    return df


def get_all_users():
    import pandas as pd
    conn = get_conn()
    df = pd.read_sql_query("SELECT id, username, role, failed_attempts FROM users", conn)
    conn.close()
    return df


# ──────────────────────────────────────────────
# SAVED QUERIES
# ──────────────────────────────────────────────

def save_query(username: str, label: str, nl_query: str, sql_query: str):
    conn = get_conn()
    conn.execute(
        "INSERT INTO saved_queries (username, label, nl_query, sql_query, created) VALUES (?,?,?,?,?)",
        (username, label, nl_query, sql_query, datetime.now().strftime("%Y-%m-%d %H:%M:%S")),
    )
    conn.commit()
    conn.close()


def get_saved_queries(username: str):
    import pandas as pd
    conn = get_conn()
    df = pd.read_sql_query(
        "SELECT * FROM saved_queries WHERE username=? ORDER BY id DESC", conn, params=[username]
    )
    conn.close()
    return df


def delete_saved_query(qid: int):
    conn = get_conn()
    conn.execute("DELETE FROM saved_queries WHERE id=?", (qid,))
    conn.commit()
    conn.close()