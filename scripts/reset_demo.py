"""Restore a clean demo audit database so a recording never touches the real audit log.

Empties every table (recommendations, decisions, manual and simulated load readings, scenario
openings) instead of deleting the file, so it also works while the demo API is running.
"""

import sqlite3
import sys
from contextlib import closing
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from src.pricing.audit.log import AUDIT_PATH, initialize

DEMO_AUDIT_PATH = Path("data/demo/pricing_audit_demo.sqlite3")
TABLES = ("decisions", "recommendations", "flight_loads", "scenario_openings")


def reset(path: Path = DEMO_AUDIT_PATH) -> dict[str, int]:
    """Create the demo database if needed and remove every row. Refuses to touch the real log."""
    if path.resolve() == AUDIT_PATH.resolve():
        raise SystemExit("Refusing to reset the real audit database.")
    initialize(path)
    with closing(sqlite3.connect(path)) as db, db:
        removed = {table: db.execute(f"DELETE FROM {table}").rowcount for table in TABLES}
    return removed


def main() -> None:
    removed = reset()
    detail = ", ".join(f"{count} {table}" for table, count in removed.items())
    print(f"Clean demo database at {DEMO_AUDIT_PATH} (removed {detail}). The real audit log was not touched.")


if __name__ == "__main__":
    main()
