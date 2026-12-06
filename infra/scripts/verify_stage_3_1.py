from __future__ import annotations

"""Repeatable Stage 3.1 compatibility, source integrity and online RLS gates."""

import argparse
import ast
from pathlib import Path
import re
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[2]
SOURCE_ROOTS = ("backend", "telegram-bot", "frontend/src", "frontend/tests", "metatrader", "infra/scripts")
EXCLUDED = {"__pycache__", ".venv", "venv", "node_modules", ".next", ".pytest_cache"}


def git(*args: str) -> str:
    return subprocess.check_output(["git", "-c", "core.safecrlf=false", *args], cwd=ROOT, text=True, encoding="utf-8")


def static_gate() -> int:
    failures: list[str] = []
    changed = set(git("diff", "--name-only", "HEAD").splitlines())
    changed.update(git("ls-files", "--others", "--exclude-standard").splitlines())
    paths = sorted({p for folder in SOURCE_ROOTS for p in (ROOT / folder).rglob("*") if p.is_file() and not EXCLUDED.intersection(p.parts)})
    python_count = mql_count = 0
    for path in paths:
        if path.suffix not in {".py", ".ts", ".tsx", ".mjs", ".cjs", ".mqh", ".mq4", ".mq5", ".txt"}:
            continue
        source = path.read_text(encoding="utf-8")
        relative = path.relative_to(ROOT).as_posix()
        if "\ufffd" in source:
            failures.append(f"Invalid Unicode replacement character: {relative}")
        if re.search(r"\b(?:TO" + r"DO|FIX" + r"ME|mock" + r"Data)\b|pass\s*#\s*place" + r"holder", source):
            failures.append(f"Unfinished source marker: {relative}")
        if path.suffix == ".py":
            python_count += 1
            try:
                tree = ast.parse(source, filename=relative, feature_version=(3, 12))
            except SyntaxError as exc:
                failures.append(f"Python 3.12 grammar: {relative}:{exc.lineno}")
                continue
            if relative in changed and not source.startswith("from __future__ import annotations"):
                failures.append(f"Missing leading postponed annotations: {relative}")
            for cls in (node for node in ast.walk(tree) if isinstance(node, ast.ClassDef)):
                shadowed = {node.name for node in cls.body if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)) and node.name in {"set", "list", "dict", "type", "tuple"}}
                for node in cls.body:
                    targets = node.targets if isinstance(node, ast.Assign) else [node.target] if isinstance(node, ast.AnnAssign) else []
                    shadowed.update(target.id for target in targets if isinstance(target, ast.Name) and target.id in {"set", "list", "dict", "type", "tuple"})
                for node in ast.walk(cls):
                    if isinstance(node, ast.Subscript) and isinstance(node.value, ast.Name) and node.value.id in shadowed:
                        failures.append(f"Class-scope builtin annotation shadowing: {relative}:{node.lineno}")
        if path.suffix in {".mqh", ".mq4", ".mq5"}:
            mql_count += 1
            stripped = re.sub(r'//[^\n]*|/\*[\s\S]*?\*/|"(?:\\.|[^"\\])*"|\'(?:\\.|[^\'\\])*\'', "", source)
            stack: list[str] = []
            pairs = {"}": "{", ")": "(", "]": "["}
            for char in stripped:
                if char in "{([":
                    stack.append(char)
                elif char in "})]" and (not stack or stack.pop() != pairs[char]):
                    failures.append(f"Unbalanced MQL delimiter: {relative}")
                    break
            if stack:
                failures.append(f"Unclosed MQL delimiter: {relative}")
            if re.search(r"\(int\)\s*(?:\([^)]*\)\s*)?(?:\w*(?:[Tt]icket|[Pp]osId|[Pp]osition)[\w]*|HistoryDealGetInteger\([^;]*DEAL_POSITION_ID)", stripped):
                failures.append(f"Narrowed MQL ticket: {relative}")
    for file in (ROOT / "backend/requirements.txt", ROOT / "telegram-bot/requirements.txt"):
        if re.search(r"(?im)^\s*(?:pan" + r"das|num" + r"py|sci" + r"py|grp" + r"cio|google-" + r"genai|play" + r"wright)\b", file.read_text(encoding="utf-8")):
            failures.append(f"Heavy dependency: {file.relative_to(ROOT)}")
    if not (ROOT / "frontend/next.config.mjs").is_file() or (ROOT / "frontend/next.config.ts").exists():
        failures.append("Incorrect Next.js config extension")
    if "echarts/core" not in (ROOT / "frontend/src/components/quant/EChartsBox.tsx").read_text(encoding="utf-8"):
        failures.append("ECharts modular imports missing")
    forbidden = [name for name in changed if Path(name).name == ".env" or (Path(name).name.startswith(".env.") and Path(name).name != ".env.example") or Path(name).name == "nginx.conf"]
    failures.extend(f"Protected path changed: {name}" for name in forbidden)
    # Compare against actual configured secret values without printing those values.
    sys.path.insert(0, str(ROOT / "backend"))
    from app.core.config import get_settings
    settings = get_settings()
    secrets = [value for key, value in settings.model_dump().items() if any(tag in key for tag in ("SECRET", "PEPPER", "BOT_TOKEN", "SERVICE_ROLE_KEY", "API_KEY")) and isinstance(value, str) and len(value) >= 16 and not value.startswith("dev-only-")]
    for name in sorted(changed):
        path = ROOT / name
        if path.is_file() and path.suffix in {".py", ".txt", ".md", ".ts", ".tsx", ".json", ".cjs", ".mqh", ".mq4", ".mq5"}:
            content = path.read_text(encoding="utf-8")
            if any(secret in content for secret in secrets):
                failures.append(f"Configured credential found in changed file: {name}")
    print(f"Python 3.12 AST: {python_count} files; MQL delimiters/tickets: {mql_count} files")
    print(f"Postponed annotations / shadowing / source markers / dependencies / protected files / configured secrets: {len(failures)} issues")
    for failure in failures:
        print(f"FAIL: {failure}")
    print(f"STATIC_EXIT={int(bool(failures))}")
    return int(bool(failures))


def live_gate() -> int:
    sys.path.insert(0, str(ROOT / "backend"))
    from app.core.config import get_settings
    from sqlalchemy import create_engine, text

    settings = get_settings()
    for args in (("upgrade", "head"), ("current",)):
        command = [sys.executable, "-m", "alembic", *args]
        result = subprocess.run(command, cwd=ROOT / "backend", capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=120)
        output = (result.stdout or "") + (result.stderr or "")
        for key, value in settings.model_dump().items():
            if isinstance(value, str) and len(value) >= 16 and any(tag in key for tag in ("SECRET", "PEPPER", "TOKEN", "KEY", "DATABASE_URL", "REDIS_URL")):
                output = output.replace(value, "[REDACTED]")
        print(f"$ python -m alembic {' '.join(args)} (exit={result.returncode})\n{output}")
        if result.returncode:
            return result.returncode
    raw = settings.DATABASE_URL_SYNC
    url = "postgresql+psycopg://" + raw.removeprefix("postgresql://") if raw.startswith("postgresql://") else raw
    engine = create_engine(url, connect_args={"sslmode": "require", "connect_timeout": 15})
    try:
        with engine.connect() as connection:
            rows = connection.execute(text("SELECT c.relname, c.relrowsecurity FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace WHERE n.nspname='public' AND c.relkind IN ('r','p') ORDER BY c.relname")).all()
            version = connection.execute(text("SELECT version_num FROM alembic_version")).scalar_one()
            for name, enabled in rows:
                print(f"public.{name}: relrowsecurity={enabled}")
            enabled_count = sum(bool(enabled) for _, enabled in rows)
            print(f"LIVE_RLS={enabled_count}/{len(rows)}; ALEMBIC_HEAD={version}")
            columns = connection.execute(text("SELECT column_name FROM information_schema.columns WHERE table_schema='public' AND table_name='trade_journal_entries' AND column_name IN ('exit_reason','exit_reason_custom') ORDER BY column_name")).scalars().all()
            print(f"Journal exit columns: {', '.join(columns)}")
            success = bool(rows) and enabled_count == len(rows) and len(columns) == 2 and version == "0004_exit_reason_enhancements"
            print(f"LIVE_EXIT={int(not success)}")
            return int(not success)
    finally:
        engine.dispose()


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--live", action="store_true", help="Apply additive migration and verify live public RLS")
    args = parser.parse_args()
    return live_gate() if args.live else static_gate()


if __name__ == "__main__":
    raise SystemExit(main())
