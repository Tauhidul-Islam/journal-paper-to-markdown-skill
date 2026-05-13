# Journal Paper to Markdown Skill

Low-token, script-first Codex skill for converting journal-paper PDFs to markdown with MinerU.

The skill keeps Codex context usage low by putting the expensive conversion workflow in bundled scripts instead of repeatedly loading implementation details into the prompt. Codex only needs the short `SKILL.md` instructions, then runs deterministic scripts for doctor checks, setup, conversion, manifests, resume, and abort cleanup.

## What It Does

- Converts one PDF or a folder of PDFs into markdown plus extracted assets.
- Uses MinerU as the only conversion backend for v1.
- Writes `<short-slug>.md`, `<short-slug>-assets/`, and `conversion-manifest.json`.
- Converts one PDF at a time with visible progress.
- Skips existing usable artifacts by default.
- Uses atomic temp writes so incomplete conversions do not corrupt final artifacts.
- Cleans up active MinerU/Python conversion trees on interruption.

## Install As A Skill

Copy `skills/pdf-to-markdown` into your Codex skills folder:

```powershell
Copy-Item -Recurse .\skills\pdf-to-markdown "$env:USERPROFILE\.codex\skills\pdf-to-markdown"
```

Restart Codex, then call:

```text
Use $pdf-to-markdown to convert this PDF into markdown and assets.
```

## Install From GitHub With Skill Installer

After this repository is published, install with:

```text
$skill-installer install https://github.com/Tauhidul-Islam/journal-paper-to-markdown-skill/tree/main/skills/pdf-to-markdown
```

Restart Codex after installation.

## Run Directly

Check dependencies:

```powershell
py -3 .\skills\pdf-to-markdown\scripts\doctor.py
```

Convert one PDF:

```powershell
py -3 .\skills\pdf-to-markdown\scripts\convert_pdf.py "C:\path\paper.pdf" --out "C:\path\markdown-output"
```

Convert a folder:

```powershell
py -3 .\skills\pdf-to-markdown\scripts\convert_pdf.py "C:\path\pdf-folder" --out "C:\path\markdown-output"
```

If MinerU is missing, ask before setup:

```powershell
py -3 .\skills\pdf-to-markdown\scripts\setup_env.py
```

Setup creates a skill-local `.venv`; it does not silently install globally.

## Plugin Packaging

This repo also includes a Codex plugin package:

```text
plugins/pdf-to-markdown/
  .codex-plugin/plugin.json
  skills/pdf-to-markdown/
```

For local plugin testing, Codex can read:

```text
.agents/plugins/marketplace.json
```

The marketplace entry points to `./plugins/pdf-to-markdown`.

## Why Not Just MinerU?

MinerU is the conversion engine. This skill adds operational safety:

- lower prompt/context usage
- standard output layout
- batch progress
- resumable manifests
- atomic final writes
- interruption cleanup
- consistent scholarly slugs

## License

MIT

