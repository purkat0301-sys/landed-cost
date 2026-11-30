# Changelog

## Unreleased

## 0.2.0 - 2026-11-30

### Added
- Shared shipments: `[shipments.<id>]` in `settings.toml` (`freight`, `currency`, `allocate_by`, `volumetric_divisor`) and new CSV columns `shipment`, `weight_kg`, `volume_m3` (per unit). Freight is split over the shipment's lines by `weight`, `volume`, `chargeable` (larger of actual and volumetric weight; default divisor 6000 cm³/kg), `value` (purchase value in base currency) or `quantity`. The share is added to any per-row `freight`.
- Missing or negative weight / volume, an unknown shipment id or a zero total stop that shipment with an error; other lines still run (exit code 1).
- `batch` prints one summary line per shipment; JSON and `-o` CSV include `shipment`.
- Python API: `Shipment`, `allocate_freight`.
- `examples/shared_shipment.csv`; `tests/test_allocation.py` (14 tests, hand-calculated splits).

### Changed
- CI: GitHub Actions are pinned to commit SHAs, and third-party Python packages are installed with `constraints-ci.txt` (exact versions, regenerated with `uv pip compile`). No code change.

## 0.1.0 - 2026-11-29

### Added
- Landed cost (CIF, duty, import VAT, recoverable VAT), unit cost with other / ad / loss costs.
- Net revenue with sales VAT, platform and payment fees, profit, margin, ROI, status.
- Exact break-even and target-margin prices.
- `batch` (CSV + TOML settings, table / CSV / JSON) and `quick` commands; example files; 11 tests.
