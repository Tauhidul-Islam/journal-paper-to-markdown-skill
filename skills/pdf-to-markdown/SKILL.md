---
name: pdf-to-markdown
description: Low-token, script-first journal-paper PDF-to-markdown conversion using MinerU. Use when Codex needs to convert one scholarly/journal PDF or a folder of journal PDFs into markdown plus extracted assets with minimal context usage, batch progress, resumable manifests, atomic writes, short scholarly filenames, and cleanup of interrupted MinerU/Python conversion jobs. Do not use for OCR-only fallback conversion of journal papers.
---

# PDF To Markdown

## Workflow

Use this low-token skill to convert PDFs into faithful markdown artifacts independent of any wiki or knowledge-base project. Prefer running the bundled scripts directly instead of loading or rewriting conversion logic into context.

Before first use on a machine, run:

```powershell
py -3 C:\Users\tauhi\.codex\skills\pdf-to-markdown\scripts\doctor.py
```

If `doctor.py` reports that MinerU is missing, ask permission before setup:

```powershell
py -3 C:\Users\tauhi\.codex\skills\pdf-to-markdown\scripts\setup_env.py
```

Do not silently install packages globally. Setup creates a skill-local `.venv`.

## Convert

Convert one PDF:

```powershell
py -3 C:\Users\tauhi\.codex\skills\pdf-to-markdown\scripts\convert_pdf.py "C:\path\paper.pdf" --out "C:\path\markdown-output"
```

Convert a folder recursively:

```powershell
py -3 C:\Users\tauhi\.codex\skills\pdf-to-markdown\scripts\convert_pdf.py "C:\path\pdf-folder" --out "C:\path\markdown-output"
```

Outputs per PDF:

- `<short-slug>.md`
- `<short-slug>-assets\`
- `conversion-manifest.json`

Default behavior skips existing usable artifacts. Use `--overwrite` only when the user explicitly wants reconversion.

## Operating Rules

- Convert one PDF at a time. Do not parallelize MinerU jobs in v1.
- Treat MinerU as the only acceptable backend for scholarly PDFs.
- Do not fall back to OCR-only output for journal papers.
- Keep completed artifacts even when a later PDF fails or is aborted.
- On interruption, kill the active MinerU process tree and delete only the current temp job folder.
- Never delete unrelated files in the output directory.

## Resources

- `scripts/doctor.py`: capability check and optional smoke test.
- `scripts/setup_env.py`: skill-local venv setup for MinerU.
- `scripts/convert_pdf.py`: atomic, manifest-driven conversion.
- `references/conversion-contract.md`: output contract, status meanings, and limitations.
