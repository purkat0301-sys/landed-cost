# Changelog

## Unreleased

### Changed
- CI: GitHub Actions are pinned to commit SHAs, and third-party Python packages are installed with `constraints-ci.txt` (exact versions, regenerated with `uv pip compile`). No code change.

## 0.1.0 - 2026-11-29

### Added
- Landed cost (CIF, duty, import VAT, recoverable VAT), unit cost with other / ad / loss costs.
- Net revenue with sales VAT, platform and payment fees, profit, margin, ROI, status.
- Exact break-even and target-margin prices.
- `batch` (CSV + TOML settings, table / CSV / JSON) and `quick` commands; example files; 11 tests.
