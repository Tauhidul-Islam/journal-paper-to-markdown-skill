from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile


SKILL_DIR = Path(__file__).resolve().parents[1]
LOCAL_VENV = SKILL_DIR / ".venv"


def main() -> int:
    parser = argparse.ArgumentParser(description="Check whether pdf-to-markdown conversion dependencies are ready.")
    parser.add_argument("--json", action="store_true", help="Print machine-readable JSON.")
    parser.add_argument("--smoke-test", action="store_true", help="Run a tiny MinerU conversion smoke test.")
    args = parser.parse_args()

    report: dict[str, object] = {
        "python": sys.version.split()[0],
        "python_executable": sys.executable,
        "skill_dir": str(SKILL_DIR),
        "local_venv": str(LOCAL_VENV),
        "mineru": {},
        "writable": {},
        "smoke_test": {"requested": args.smoke_test, "ok": None, "message": ""},
        "ok": False,
    }

    mineru = find_mineru()
    mineru_info: dict[str, object] = {"path": str(mineru) if mineru else "", "available": mineru is not None, "version": ""}
    if mineru:
        completed = subprocess.run([str(mineru), "--version"], capture_output=True, text=True, check=False)
        mineru_info["version"] = (completed.stdout or completed.stderr or "").strip()
        mineru_info["version_check_exit_code"] = completed.returncode
    report["mineru"] = mineru_info

    writable: dict[str, object] = {}
    for label, directory in {"skill_dir": SKILL_DIR, "temp": Path(tempfile.gettempdir())}.items():
        writable[label] = can_write(directory)
    report["writable"] = writable

    if args.smoke_test and mineru:
        report["smoke_test"] = run_smoke_test(mineru)

    report["ok"] = bool(mineru and all(bool(value) for value in writable.values()))
    if args.smoke_test:
        smoke = report["smoke_test"]
        report["ok"] = bool(report["ok"] and isinstance(smoke, dict) and smoke.get("ok"))

    if args.json:
        print(json.dumps(report, indent=2))
    else:
        print_human(report)
    return 0 if report["ok"] else 1


def find_mineru() -> Path | None:
    env_path = os.environ.get("PDF_TO_MARKDOWN_MINERU")
    candidates: list[Path | None] = [
        Path(env_path) if env_path else None,
        LOCAL_VENV / "Scripts" / "mineru.exe",
        LOCAL_VENV / "bin" / "mineru",
        Path(shutil.which("mineru")) if shutil.which("mineru") else None,
        Path(sys.executable).resolve().parent / "Scripts" / "mineru.exe",
        Path(sys.executable).resolve().parent / "bin" / "mineru",
    ]
    for candidate in candidates:
        if candidate and candidate.exists():
            return candidate
    return None


def can_write(directory: Path) -> bool:
    try:
        directory.mkdir(parents=True, exist_ok=True)
        probe = directory / f".pdf-to-md-doctor-{os.getpid()}.tmp"
        probe.write_text("ok", encoding="utf-8")
        probe.unlink(missing_ok=True)
        return True
    except OSError:
        return False


def run_smoke_test(mineru: Path) -> dict[str, object]:
    with tempfile.TemporaryDirectory(prefix="pdf-to-md-smoke-") as tmp:
        tmp_path = Path(tmp)
        pdf_path = tmp_path / "smoke.pdf"
        out_dir = tmp_path / "out"
        pdf_path.write_bytes(
            b"%PDF-1.4\n"
            b"1 0 obj << /Type /Catalog /Pages 2 0 R >> endobj\n"
            b"2 0 obj << /Type /Pages /Kids [3 0 R] /Count 1 >> endobj\n"
            b"3 0 obj << /Type /Page /Parent 2 0 R /MediaBox [0 0 200 200] /Contents 4 0 R /Resources << >> >> endobj\n"
            b"4 0 obj << /Length 44 >> stream\nBT /F1 12 Tf 20 100 Td (smoke test) Tj ET\nendstream endobj\n"
            b"xref\n0 5\n0000000000 65535 f \n0000000009 00000 n \n0000000058 00000 n \n0000000115 00000 n \n0000000217 00000 n \n"
            b"trailer << /Root 1 0 R /Size 5 >>\nstartxref\n310\n%%EOF\n"
        )
        completed = subprocess.run(
            [
                str(mineru),
                "-p",
                str(pdf_path),
                "-o",
                str(out_dir),
                "-b",
                "pipeline",
                "-m",
                "auto",
                "-l",
                "en",
                "-f",
                "true",
                "-t",
                "true",
            ],
            capture_output=True,
            text=True,
            check=False,
        )
        markdowns = list(out_dir.rglob("*.md"))
        return {
            "requested": True,
            "ok": completed.returncode == 0 and bool(markdowns),
            "exit_code": completed.returncode,
            "message": (completed.stderr or completed.stdout or "").strip()[-1000:],
        }


def print_human(report: dict[str, object]) -> None:
    mineru = report["mineru"]
    assert isinstance(mineru, dict)
    print("PDF to Markdown doctor")
    print(f"Python: {report['python']} ({report['python_executable']})")
    print(f"Skill dir: {report['skill_dir']}")
    if mineru.get("available"):
        print(f"MinerU: OK ({mineru.get('path')})")
        if mineru.get("version"):
            print(f"MinerU version: {mineru.get('version')}")
    else:
        print("MinerU: MISSING")
        print("Run setup_env.py after explicit permission, or set PDF_TO_MARKDOWN_MINERU.")
    writable = report["writable"]
    assert isinstance(writable, dict)
    for name, ok in writable.items():
        print(f"Writable {name}: {'OK' if ok else 'FAILED'}")
    smoke = report["smoke_test"]
    if isinstance(smoke, dict) and smoke.get("requested"):
        print(f"Smoke test: {'OK' if smoke.get('ok') else 'FAILED'}")
        if smoke.get("message"):
            print(str(smoke["message"]))
    print(f"Overall: {'OK' if report['ok'] else 'FAILED'}")


if __name__ == "__main__":
    raise SystemExit(main())
