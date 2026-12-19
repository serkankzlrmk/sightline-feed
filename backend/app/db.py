"""Feed's own SQLite database: connection settings and migrations.

Migrations are plain SQL files in app/migrations, named NNN_description.sql and
applied in order. The applied version is kept in SQLite's `user_version`.
"""

import sqlite3
from pathlib import Path

MIGRATIONS_DIR = Path(__file__).parent / "migrations"


def connect(path: Path) -> sqlite3.Connection:
    path.parent.mkdir(parents=True, exist_ok=True)
    # Autocommit mode: multi-statement writes open their own BEGIN ... COMMIT.
    # check_same_thread off: FastAPI may open a request's connection in one worker thread and
    # run the endpoint in another. Each connection still serves one request at a time.
    conn = sqlite3.connect(path, timeout=5, isolation_level=None, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode = WAL")
    conn.execute("PRAGMA synchronous = NORMAL")
    conn.execute("PRAGMA foreign_keys = ON")
    conn.execute("PRAGMA busy_timeout = 5000")
    return conn


def migrations() -> list[tuple[int, Path]]:
    found = []
    for path in sorted(MIGRATIONS_DIR.glob("*.sql")):
        number = int(path.name.split("_", 1)[0])
        found.append((number, path))
    numbers = [n for n, _ in found]
    if numbers != list(range(1, len(numbers) + 1)):
        raise RuntimeError(f"Migration numbers must be 1..N with no gaps, got {numbers}")
    return found


def migrate(conn: sqlite3.Connection) -> int:
    """Apply pending migrations. Each runs in its own transaction. Returns the new version."""
    current = conn.execute("PRAGMA user_version").fetchone()[0]
    for number, path in migrations():
        if number <= current:
            continue
        sql = path.read_text()
        conn.execute("BEGIN")
        try:
            # executescript would commit first, so run statements one by one.
            for statement in _split_sql(sql):
                conn.execute(statement)
            conn.execute(f"PRAGMA user_version = {number}")
            conn.execute("COMMIT")
        except Exception:
            conn.execute("ROLLBACK")
            raise
        current = number
    return current


def _split_sql(sql: str) -> list[str]:
    """Split a migration into statements. Migrations must not use triggers (no inner ';')."""
    lines = [line for line in sql.splitlines() if not line.strip().startswith("--")]
    return [s.strip() for s in "\n".join(lines).split(";") if s.strip()]
