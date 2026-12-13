"""Pre-submission self-check. Prints PASS / FAIL / SKIP per item and exits 1 if anything fails.

    .venv\\Scripts\\python.exe scripts\\submission_check.py            full check (runs the tests and a clean pipeline)
    .venv\\Scripts\\python.exe scripts\\submission_check.py --quick    skip the slow test and pipeline runs
"""

import argparse
import re
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

REQUIRED_SECTIONS = {
    "summary": r"^## Summary", "problem and users": r"^## Problem and users", "AI techniques": r"^## AI techniques",
    "data source and licence": r"^## Data source and licen[cs]e", "architecture": r"^## Architecture", "results": r"^## Results",
    "analysis": r"^## Analysis", "quick start": r"^## Quick start", "tests": r"^## (Running the )?[Tt]ests",
    "demo walkthrough": r"^## Demo", "project structure": r"^## Project structure", "team contributions": r"^## Team",
    "credits and references": r"^## Credits", "academic integrity": r"^## Academic integrity", "troubleshooting": r"^## Troubleshooting",
}
SECRET_PATTERNS = [r"AKIA[0-9A-Z]{16}", r"sk-[A-Za-z0-9]{20,}", r"ghp_[A-Za-z0-9]{30,}", r"xox[bp]-[A-Za-z0-9-]+",
                   r"-----BEGIN [A-Z ]*PRIVATE KEY-----", r"(?i)(api[_-]?key|secret|password|token)\s*[:=]\s*['\"][^'\"\s]{8,}['\"]"]
MAX_BYTES = 50 * 1024 * 1024
results: list[tuple[str, str, str]] = []


def git(*args: str) -> str:
    return subprocess.run(["git", *args], cwd=ROOT, capture_output=True, text=True, encoding="utf-8").stdout


def record(name: str, status: str, detail: str = "") -> None:
    results.append((status, name, detail))
    print(f"[{status:<4}] {name}" + (f": {detail}" if detail else ""), flush=True)


def tracked() -> list[str]:
    return [line for line in git("ls-files").splitlines() if line]


def check_readme() -> None:
    text = (ROOT / "README.md").read_text(encoding="utf-8") if (ROOT / "README.md").exists() else ""
    missing = [name for name, pattern in REQUIRED_SECTIONS.items() if not re.search(pattern, text, re.M)]
    record("README has every required section", "FAIL" if missing else "PASS", f"missing: {', '.join(missing)}" if missing else "")
    files = set(tracked())
    referenced = sorted({path.rstrip(".,)") for path in re.findall(r"(?<![\w/.])((?:scripts|docs|reports|config|data|src|tests)/[\w./-]+\.\w+)", text.replace("\\", "/"))})
    generated = ("data/processed/", "models/")  # rebuilt by the bootstrap, deliberately not committed
    absent = [path for path in referenced if path not in files and not (ROOT / path).is_dir() and not path.startswith(generated)]
    record("Every file the README mentions is tracked", "FAIL" if absent else "PASS", ", ".join(absent) if absent else f"{len(referenced)} paths")
    pattern = re.compile(r"\[(?:[A-Z][A-Z /]{2,}:[^\]]*|TODO[^\]]*|NAME|YouTube link[^\]]*|GitHub link[^\]]*)\]")
    for doc in ("README.md", "docs/CONTRIBUTIONS.md", "docs/VIDEO_SCRIPT.md", "docs/LIMITATIONS.md", "docs/SPOT_CHECK.md"):
        found = pattern.findall((ROOT / doc).read_text(encoding="utf-8")) if (ROOT / doc).exists() else []
        record(f"Placeholders for humans in {doc}", "SKIP" if found else "PASS", f"{len(found)} to fill in" if found else "none left")


def check_license_and_requirements() -> None:
    licence = ROOT / "LICENSE"
    record("LICENSE exists", "PASS" if licence.exists() and licence.stat().st_size > 100 else "FAIL")
    lines = [line.strip() for line in (ROOT / "requirements.txt").read_text(encoding="utf-8").splitlines() if line.strip() and not line.startswith("#")]
    unpinned = [line for line in lines if not re.fullmatch(r"[A-Za-z0-9_.\-\[\]]+==[\w.]+", line)]
    record("requirements.txt is fully pinned", "FAIL" if unpinned or not lines else "PASS", ", ".join(unpinned) if unpinned else f"{len(lines)} packages")


def check_secrets_and_files() -> None:
    files = tracked()
    risky = [f for f in files if re.search(r"(^|/)\.env($|\.)|\.pem$|\.key$|id_rsa|credentials", f)]
    hits = []
    for name in files:
        path = ROOT / name
        if path.suffix.lower() in {".xlsx", ".png", ".jpg", ".pdf", ".joblib", ".npy"} or not path.is_file():
            continue
        text = path.read_text(encoding="utf-8", errors="ignore")
        hits += [f"{name}: {pattern[:20]}" for pattern in SECRET_PATTERNS if re.search(pattern, text)]
    record("No secrets or key files tracked", "FAIL" if risky or hits else "PASS", "; ".join(risky + hits))
    sqlite = [f for f in files if re.search(r"\.(sqlite3?|db)(-journal|-wal|-shm)?$", f)]
    large = [f for f in files if (ROOT / f).is_file() and (ROOT / f).stat().st_size > MAX_BYTES]
    record("No sqlite files or files over 50 MB tracked", "FAIL" if sqlite or large else "PASS", ", ".join(sqlite + large))
    raw = [f for f in files if re.match(r"data/raw/(scrapes/)?[^/]+\.(xlsx|csv)$", f)]
    on_disk = sorted(p.relative_to(ROOT).as_posix() for p in (ROOT / "data/raw").rglob("*") if p.suffix in {".xlsx", ".csv"} and not p.name.startswith("~$"))
    untracked = [f for f in on_disk if f not in raw]
    record("Raw data files are tracked", "PASS" if raw and not untracked else "FAIL",
           f"{len(raw)} tracked" + (f"; untracked: {', '.join(untracked)}" if untracked else ""))


def check_tests() -> None:
    result = subprocess.run([sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider"], cwd=ROOT, capture_output=True, text=True)
    summary = (result.stdout.strip().splitlines() or ["no output"])[-1]
    passed = re.search(r"(\d+) passed", summary)
    numbers = (ROOT / "docs/NUMBERS.md").read_text(encoding="utf-8") if (ROOT / "docs/NUMBERS.md").exists() else ""
    claimed = re.search(r"Tests passing: \*\*(\d+)\*\*", numbers)
    ok = result.returncode == 0 and passed is not None
    record("Tests pass", "PASS" if ok else "FAIL", summary)
    if ok and claimed:
        same = int(claimed.group(1)) == int(passed.group(1))
        record("Test count matches NUMBERS.md", "PASS" if same else "FAIL", f"suite {passed.group(1)}, NUMBERS.md {claimed.group(1)}")


def check_clean_pipeline() -> None:
    """Load the committed raw files into an empty folder and compare with the live archive and NUMBERS.md."""
    import contextlib
    import io

    from src.pricing.data.clean import LONG_PATH, RAW_DIR, data_summary, read_fares, run_pipeline

    with tempfile.TemporaryDirectory() as directory:
        out, report = Path(directory) / "fares_long.csv", Path(directory) / "quality.md"
        with contextlib.redirect_stdout(io.StringIO()):
            fares = run_pipeline(ROOT / RAW_DIR, out, report)
            again = run_pipeline(ROOT / RAW_DIR, out, report)
        fresh = data_summary(read_fares(out), out)
    detail = f"{fresh['rows']:,} rows, {fares['flight_id'].nunique():,} flights, {fresh['scrape_days']} scrape days"
    numbers = (ROOT / "docs/NUMBERS.md").read_text(encoding="utf-8")
    expected = [re.search(pattern, numbers).group(1).replace(",", "") for pattern in
                (r"Observations after loading the three workbooks \| ([\d,]+)", r"Distinct flights \| ([\d,]+)", r"Scrape days \| (\d+)")]
    matches = [str(fresh["rows"]), str(fares["flight_id"].nunique()), str(fresh["scrape_days"])] == expected
    idempotent = again.attrs["refresh"]["new_rows"] == 0 and len(again) == len(fares)
    live = (ROOT / LONG_PATH).exists() and data_summary(read_fares(ROOT / LONG_PATH), ROOT / LONG_PATH)["data_hash"] == fresh["data_hash"]
    record("Clean-state pipeline reproduces NUMBERS.md", "PASS" if matches else "FAIL", detail)
    record("Loading the raw files twice adds no rows", "PASS" if idempotent else "FAIL")
    record("Clean rebuild has the same data fingerprint as the archive", "PASS" if live else "FAIL", fresh["data_hash"][:12])


def check_numbers() -> None:
    result = subprocess.run([sys.executable, str(ROOT / "scripts/make_numbers.py"), "--check"], cwd=ROOT, capture_output=True, text=True, encoding="utf-8")
    record("docs/NUMBERS.md is up to date", "PASS" if result.returncode == 0 else "FAIL", (result.stdout.strip().splitlines() or [""])[-1])


def check_git() -> None:
    tags = git("tag", "--points-at", "HEAD").split()
    if "final" in tags:
        record('Tag "final" points at HEAD', "PASS")
    elif "final" in git("tag").split():
        record('Tag "final" points at HEAD', "FAIL", "the tag exists but points at another commit")
    else:
        record('Tag "final" points at HEAD', "SKIP", "not tagged yet")
    dirty = [line for line in git("status", "--porcelain").splitlines() if line]
    record("Working tree is clean", "FAIL" if dirty else "PASS", f"{len(dirty)} uncommitted change(s)" if dirty else "")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--quick", action="store_true", help="Skip running the tests and the clean pipeline.")
    args = parser.parse_args()
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    check_readme()
    check_license_and_requirements()
    check_secrets_and_files()
    if args.quick:
        record("Tests pass", "SKIP", "--quick")
        record("Clean-state pipeline reproduces NUMBERS.md", "SKIP", "--quick")
    else:
        check_tests()
        check_clean_pipeline()
    check_numbers()
    check_git()
    failed = [name for status, name, _ in results if status == "FAIL"]
    print(f"\n{len(results) - len(failed)} of {len(results)} checks passed or skipped." + (f" FAILED: {'; '.join(failed)}" if failed else ""))
    raise SystemExit(1 if failed else 0)


if __name__ == "__main__":
    main()
