"""Recreate an empty demo audit database so a recording never touches the real audit log."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from src.pricing.audit.log import initialize

DEMO_AUDIT_PATH = Path("data/demo/pricing_audit_demo.sqlite3")


def main() -> None:
    DEMO_AUDIT_PATH.parent.mkdir(parents=True, exist_ok=True)
    for suffix in ("", "-journal", "-wal", "-shm"):
        Path(f"{DEMO_AUDIT_PATH}{suffix}").unlink(missing_ok=True)
    initialize(DEMO_AUDIT_PATH)
    print(f"Clean demo database created at {DEMO_AUDIT_PATH}. The real audit log was not touched.")


if __name__ == "__main__":
    main()
