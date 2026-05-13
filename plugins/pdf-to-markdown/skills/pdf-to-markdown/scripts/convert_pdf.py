from __future__ import annotations

import argparse
from dataclasses import asdict, dataclass
import html
import json
import os
from pathlib import Path
import re
import shutil
import signal
import subprocess
import sys
import tempfile
import time
import uuid


SKILL_DIR = Path(__file__).resolve().parents[1]
LOCAL_VENV = SKILL_DIR / ".venv"
MANIFEST_NAME = "conversion-manifest.json"
WORK_DIR_NAME = ".pdf-to-markdown-work"

ACTIVE_PROCESS: subprocess.Popen[str] | None = None
ACTIVE_TEMP_DIR: Path | None = None
ACTIVE_MANIFEST: Path | None = None
ACTIVE_JOB_KEY: str | None = None


@dataclass
class ManifestEntry:
    source_path: str
    slug: str
    markdown_path: str
    assets_path: str
    status: str
    started_at: str = ""
    completed_at: str = ""
    error: str = ""
    mineru_version: str = ""


def main() -> int:
    parser = argparse.ArgumentParser(description="Convert one PDF or a folder of PDFs to markdown with MinerU.")
    parser.add_argument("input", type=Path, help="PDF file or folder containing PDFs.")
    parser.add_argument("--out", type=Path, required=True, help="Output directory for markdown and assets.")
    parser.add_argument("--overwrite", action="store_true", help="Reconvert even when a usable artifact exists.")
    parser.add_argument("--slug", help="Custom slug for a single PDF input.")
    parser.add_argument("--lang", default="en", help="MinerU language argument. Default: en.")
    parser.add_argument("--backend", default="pipeline", help="MinerU backend. Default: pipeline.")
    parser.add_argument("--method", default="auto", help="MinerU method. Default: auto.")
    args = parser.parse_args()

    input_path = args.input.resolve()
    output_dir = args.out.resolve()
    output_dir.mkdir(parents=True, exist_ok=True)

    pdfs = discover_pdfs(input_path)
    if not pdfs:
        print(f"No PDFs found: {input_path}")
        return 1
    if args.slug and len(pdfs) != 1:
        print("--slug can only be used with a single PDF input.")
        return 1

    mineru = find_mineru()
    if mineru is None:
        print("MinerU is not available.")
        print(f"Run: py -3 {SKILL_DIR / 'scripts' / 'doctor.py'}")
        print(f"Then, after permission: py -3 {SKILL_DIR / 'scripts' / 'setup_env.py'}")
        return 2

    register_signal_handlers()
    manifest_path = output_dir / MANIFEST_NAME
    manifest = load_manifest(manifest_path)
    mineru_version = get_mineru_version(mineru)

    print(f"Found {len(pdfs)} PDF(s).")
    for index, pdf_path in enumerate(pdfs, start=1):
        slug = slugify(args.slug) if args.slug else derive_slug(pdf_path)
        md_path = output_dir / f"{slug}.md"
        assets_path = output_dir / f"{slug}-assets"
        key = str(pdf_path)

        entry = ManifestEntry(
            source_path=str(pdf_path),
            slug=slug,
            markdown_path=str(md_path),
            assets_path=str(assets_path),
            status="pending",
            mineru_version=mineru_version,
        )
        manifest[key] = asdict(entry)
        save_manifest(manifest_path, manifest)

        if not args.overwrite and artifact_is_usable(md_path):
            manifest[key].update(
                {
                    "status": "skipped",
                    "completed_at": now(),
                    "error": "",
                    "markdown_path": str(md_path),
                    "assets_path": str(assets_path),
                }
            )
            save_manifest(manifest_path, manifest)
            print(f"[{index}/{len(pdfs)}] skipped existing -> {md_path.name}")
            continue

        print(f"[{index}/{len(pdfs)}] converting {pdf_path.name}")
        try:
            convert_one(
                pdf_path=pdf_path,
                output_dir=output_dir,
                slug=slug,
                mineru=mineru,
                manifest=manifest,
                manifest_path=manifest_path,
                lang=args.lang,
                backend=args.backend,
                method=args.method,
                mineru_version=mineru_version,
            )
            print(f"[{index}/{len(pdfs)}] done -> {md_path.name}")
        except KeyboardInterrupt:
            mark_aborted(manifest, manifest_path, key, "Interrupted by user.")
            print(f"[{index}/{len(pdfs)}] aborted -> {pdf_path.name}")
            return 130
        except Exception as exc:
            manifest[key].update({"status": "failed", "completed_at": now(), "error": str(exc)})
            save_manifest(manifest_path, manifest)
            print(f"[{index}/{len(pdfs)}] failed -> {pdf_path.name}: {exc}")

    return 0


def discover_pdfs(input_path: Path) -> list[Path]:
    if input_path.is_file():
        return [input_path] if input_path.suffix.lower() == ".pdf" else []
    if input_path.is_dir():
        return sorted(path.resolve() for path in input_path.rglob("*.pdf") if path.is_file())
    return []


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


def get_mineru_version(mineru: Path) -> str:
    completed = subprocess.run([str(mineru), "--version"], capture_output=True, text=True, check=False)
    return (completed.stdout or completed.stderr or "").strip()


def convert_one(
    pdf_path: Path,
    output_dir: Path,
    slug: str,
    mineru: Path,
    manifest: dict[str, dict],
    manifest_path: Path,
    lang: str,
    backend: str,
    method: str,
    mineru_version: str,
) -> None:
    global ACTIVE_TEMP_DIR, ACTIVE_MANIFEST, ACTIVE_JOB_KEY
    key = str(pdf_path)
    work_root = output_dir / WORK_DIR_NAME
    work_root.mkdir(parents=True, exist_ok=True)
    job_dir = work_root / f"{slug}-{uuid.uuid4().hex[:8]}"
    temp_input = job_dir / "input"
    temp_output = job_dir / "mineru-output"
    temp_final = job_dir / "final"
    temp_assets = temp_final / f"{slug}-assets"
    temp_input.mkdir(parents=True, exist_ok=True)
    temp_output.mkdir(parents=True, exist_ok=True)
    temp_final.mkdir(parents=True, exist_ok=True)
    temp_assets.mkdir(parents=True, exist_ok=True)

    ACTIVE_TEMP_DIR = job_dir
    ACTIVE_MANIFEST = manifest_path
    ACTIVE_JOB_KEY = key

    final_md = output_dir / f"{slug}.md"
    final_assets = output_dir / f"{slug}-assets"

    manifest[key].update(
        {
            "status": "running",
            "started_at": now(),
            "completed_at": "",
            "error": "",
            "mineru_version": mineru_version,
            "markdown_path": str(final_md),
            "assets_path": str(final_assets),
        }
    )
    save_manifest(manifest_path, manifest)

    safe_pdf = temp_input / f"{sanitize_stem(slug)}.pdf"
    shutil.copy2(pdf_path, safe_pdf)

    env = os.environ.copy()
    env["NO_PROXY"] = "localhost,127.0.0.1"
    env["no_proxy"] = "localhost,127.0.0.1"
    env["TEMP"] = str(job_dir)
    env["TMP"] = str(job_dir)
    env["TMPDIR"] = str(job_dir)

    run_mineru(
        mineru=mineru,
        pdf_path=safe_pdf,
        output_dir=temp_output,
        env=env,
        lang=lang,
        backend=backend,
        method=method,
    )

    markdown_candidates = sorted(temp_output.rglob("*.md"))
    if not markdown_candidates:
        raise RuntimeError("MinerU did not produce a markdown file.")

    mineru_md = markdown_candidates[0]
    markdown = mineru_md.read_text(encoding="utf-8", errors="replace")
    markdown = rewrite_asset_paths(markdown, f"{slug}-assets")
    markdown = clean_markdown(markdown)
    temp_md = temp_final / f"{slug}.md"
    temp_md.write_text(markdown, encoding="utf-8")

    image_dir = mineru_md.parent / "images"
    if image_dir.exists():
        for source_path in sorted(image_dir.iterdir()):
            if source_path.is_file():
                shutil.copy2(source_path, temp_assets / source_path.name)

    if final_assets.exists():
        shutil.rmtree(final_assets, ignore_errors=True)
    if final_md.exists():
        final_md.unlink()
    shutil.move(str(temp_md), str(final_md))
    if temp_assets.exists() and any(temp_assets.iterdir()):
        shutil.move(str(temp_assets), str(final_assets))
    elif final_assets.exists():
        shutil.rmtree(final_assets, ignore_errors=True)

    manifest[key].update({"status": "done", "completed_at": now(), "error": ""})
    save_manifest(manifest_path, manifest)
    shutil.rmtree(job_dir, ignore_errors=True)
    ACTIVE_TEMP_DIR = None
    ACTIVE_MANIFEST = None
    ACTIVE_JOB_KEY = None


def run_mineru(
    mineru: Path,
    pdf_path: Path,
    output_dir: Path,
    env: dict[str, str],
    lang: str,
    backend: str,
    method: str,
) -> None:
    command = [
        str(mineru),
        "-p",
        str(pdf_path),
        "-o",
        str(output_dir),
        "-b",
        backend,
        "-m",
        method,
        "-l",
        lang,
        "-f",
        "true",
        "-t",
        "true",
    ]
    completed = run_child(command, env)
    if completed.returncode != 0:
        message = (completed.stderr or completed.stdout or "").strip()
        raise RuntimeError(message or f"MinerU exited with code {completed.returncode}")


def run_child(command: list[str], env: dict[str, str]) -> subprocess.CompletedProcess[str]:
    global ACTIVE_PROCESS
    if os.name == "nt":
        process = subprocess.Popen(command, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, env=env)
    else:
        process = subprocess.Popen(
            command,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            env=env,
            start_new_session=True,
        )
    ACTIVE_PROCESS = process
    stdout, stderr = process.communicate()
    ACTIVE_PROCESS = None
    return subprocess.CompletedProcess(command, process.returncode, stdout, stderr)


def register_signal_handlers() -> None:
    def handler(signum, frame) -> None:  # type: ignore[no-untyped-def]
        cleanup_active_job(f"Received signal {signum}.")
        raise KeyboardInterrupt

    signal.signal(signal.SIGINT, handler)
    if hasattr(signal, "SIGTERM"):
        signal.signal(signal.SIGTERM, handler)


def cleanup_active_job(reason: str) -> None:
    if ACTIVE_PROCESS is not None and ACTIVE_PROCESS.poll() is None:
        kill_process_tree(ACTIVE_PROCESS.pid)
    if ACTIVE_TEMP_DIR is not None:
        shutil.rmtree(ACTIVE_TEMP_DIR, ignore_errors=True)
    if ACTIVE_MANIFEST and ACTIVE_JOB_KEY:
        manifest = load_manifest(ACTIVE_MANIFEST)
        mark_aborted(manifest, ACTIVE_MANIFEST, ACTIVE_JOB_KEY, reason)


def kill_process_tree(pid: int) -> None:
    if os.name == "nt":
        subprocess.run(["taskkill", "/PID", str(pid), "/T", "/F"], capture_output=True, text=True, check=False)
        return
    try:
        os.killpg(os.getpgid(pid), signal.SIGTERM)
    except OSError:
        pass


def mark_aborted(manifest: dict[str, dict], manifest_path: Path, key: str, reason: str) -> None:
    if key in manifest:
        manifest[key].update({"status": "aborted", "completed_at": now(), "error": reason})
        save_manifest(manifest_path, manifest)


def load_manifest(path: Path) -> dict[str, dict]:
    if not path.exists():
        return {}
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError):
        return {}
    if isinstance(payload, dict) and isinstance(payload.get("sources"), dict):
        return payload["sources"]
    if isinstance(payload, dict):
        return payload
    return {}


def save_manifest(path: Path, manifest: dict[str, dict]) -> None:
    payload = {"updated_at": now(), "sources": manifest}
    tmp = path.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    tmp.replace(path)


def now() -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%S%z")


def artifact_is_usable(path: Path) -> bool:
    if not path.exists() or not path.is_file():
        return False
    try:
        text = path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return False
    cleaned = " ".join(text.split())
    if len(cleaned) < 500:
        return False
    substantial = [line for line in text.splitlines() if len(line.strip()) >= 40 and re.search(r"[A-Za-z]", line)]
    return len(substantial) >= 5


def derive_slug(pdf_path: Path) -> str:
    stem = pdf_path.stem
    year_match = re.search(r"\b(19|20)\d{2}\b", stem)
    if not year_match:
        return slugify(stem)[:120] or "document"

    year = year_match.group(0)
    before_year = stem[: year_match.start()]
    after_year = stem[year_match.end() :]

    author_match = re.search(r"[A-Za-z][A-Za-z'`-]+", before_year)
    author = author_match.group(0) if author_match else "document"

    title_words = re.findall(r"[A-Za-z][A-Za-z0-9'`-]+", after_year)
    stop_words = {"a", "an", "and", "of", "the", "in", "on", "for", "to", "with"}
    title_words = [word for word in title_words if word.lower() not in stop_words]
    title_stub = "-".join(slugify(word) for word in title_words[:2] if slugify(word))
    pieces = [author, "et", "al", year]
    if title_stub:
        pieces.append(title_stub)
    return slugify("-".join(pieces))[:120] or "document"


def slugify(value: str) -> str:
    value = value.lower()
    value = re.sub(r"[^a-z0-9]+", "-", value)
    value = re.sub(r"-+", "-", value)
    return value.strip("-")


def sanitize_stem(value: str) -> str:
    return slugify(value) or "document"


def rewrite_asset_paths(markdown: str, asset_dir_name: str) -> str:
    markdown = re.sub(r"\]\((?:\./)?images/([^)]+)\)", rf"]({asset_dir_name}/\1)", markdown)
    markdown = re.sub(r"\]\((?:\./)?([A-Za-z0-9_. -]+\.(?:png|jpg|jpeg|gif|webp))\)", rf"]({asset_dir_name}/\1)", markdown)
    markdown = re.sub(r"src=[\"'](?:\./)?images/([^\"']+)[\"']", rf'src="{asset_dir_name}/\1"', markdown)
    return markdown


def clean_markdown(markdown: str) -> str:
    markdown = fix_mojibake(html.unescape(markdown))
    lines = [line.rstrip() for line in markdown.splitlines()]
    output: list[str] = []
    blank_count = 0
    for line in lines:
        if not line:
            blank_count += 1
            if blank_count <= 2:
                output.append("")
            continue
        blank_count = 0
        output.append(line)
    return "\n".join(output).strip() + "\n"


def fix_mojibake(text: str) -> str:
    replacements = {
        "â€“": "-",
        "â€”": "-",
        "Â°": "deg",
        "Â±": "+/-",
        "Ã…": "A",
        "Î±": "alpha",
        "Î²": "beta",
        "Î»": "lambda",
    }
    for source, target in replacements.items():
        text = text.replace(source, target)
    return text


if __name__ == "__main__":
    raise SystemExit(main())
