from __future__ import annotations

import argparse
from pathlib import Path
import subprocess
import sys
import venv


SKILL_DIR = Path(__file__).resolve().parents[1]
VENV_DIR = SKILL_DIR / ".venv"
DEFAULT_PACKAGES = ["mineru"]


def main() -> int:
    parser = argparse.ArgumentParser(description="Create a skill-local venv and install MinerU dependencies.")
    parser.add_argument("--venv", type=Path, default=VENV_DIR, help="Virtual environment path.")
    parser.add_argument("--package", action="append", dest="packages", help="Package spec to install. Can be repeated.")
    parser.add_argument("--force", action="store_true", help="Recreate the venv if it already exists.")
    args = parser.parse_args()

    venv_dir = args.venv.resolve()
    packages = args.packages or DEFAULT_PACKAGES

    if venv_dir.exists() and args.force:
        raise SystemExit("Refusing to delete an existing venv automatically. Remove it manually, then rerun setup.")

    if not venv_dir.exists():
        print(f"Creating skill-local venv: {venv_dir}")
        venv.EnvBuilder(with_pip=True, clear=False).create(venv_dir)
    else:
        print(f"Using existing venv: {venv_dir}")

    python = venv_python(venv_dir)
    if not python.exists():
        raise SystemExit(f"Could not find venv Python at {python}")

    run([str(python), "-m", "pip", "install", "--upgrade", "pip"])
    run([str(python), "-m", "pip", "install", *packages])

    print("Setup complete.")
    print(f"Python: {python}")
    print("Run doctor.py to verify MinerU is available.")
    return 0


def venv_python(venv_dir: Path) -> Path:
    if sys.platform == "win32":
        return venv_dir / "Scripts" / "python.exe"
    return venv_dir / "bin" / "python"


def run(command: list[str]) -> None:
    print("+ " + " ".join(command))
    completed = subprocess.run(command, check=False)
    if completed.returncode != 0:
        raise SystemExit(completed.returncode)


if __name__ == "__main__":
    raise SystemExit(main())
