# Conversion Contract

This skill wraps MinerU. It does not replace MinerU or synthesize wiki pages.

## Output Layout

For each source PDF, the converter writes:

- `<slug>.md`
- `<slug>-assets/`

The output directory also contains `conversion-manifest.json`.

Markdown image links must be relative and point into `<slug>-assets/`.

## Slug Rule

Default slug format:

`firstauthor-et-al-year-first-two-title-words`

If the filename does not contain a year, the converter falls back to a sanitized filename slug.

## Manifest Statuses

- `pending`: discovered but not started
- `running`: current active conversion
- `done`: final markdown and assets were written
- `skipped`: usable markdown already existed and overwrite was not requested
- `failed`: MinerU failed or produced no markdown
- `aborted`: interrupted while this PDF was running

## Atomic Writes

The converter writes into `.pdf-to-markdown-work/<job-id>/` first. Final markdown and assets are moved into place only after MinerU succeeds.

On abort, delete only the current job temp folder. Do not delete completed artifacts.

## Quality Policy

MinerU is the only v1 backend. OCR-only fallback is intentionally not used for scholarly papers because it produces low-quality markdown, poor equations, and unreliable table/figure structure.
