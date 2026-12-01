> **Importing products and not sure what each unit really costs you, or what price still makes a profit? Start here.**
> landed-cost turns purchase price, freight, duty, VAT, platform fees and ad spend into landed cost, profit, margin, break-even price and target price for every SKU.

<div align="center">

# landed-cost

**Landed cost and pricing math for importers and online sellers. Library + CLI, exact decimals.**

[![CI](https://github.com/purkat0301-sys/landed-cost/actions/workflows/ci.yml/badge.svg)](https://github.com/purkat0301-sys/landed-cost/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)
[![Python 3.10+](https://img.shields.io/badge/python-3.10%2B-3776AB.svg)](pyproject.toml)

<img src="docs/demo.png" alt="landed-cost batch output for three example SKUs" width="900">

<sub>Real output of <code>landed-cost batch examples/skus.csv --settings examples/settings.toml</code>. All rates in the example are made up.</sub>

</div>

---

## Why

"I buy it for 62 CNY and sell it for 24.99" is not a margin. Between the two sit freight split per unit, currency conversion, customs duty, import VAT, marketplace commission, payment fees, packaging, ads and returns.
Most sellers do this in a spreadsheet that breaks the first time a rate changes. This tool keeps the math in one tested place and works on a whole CSV of SKUs at once.

## Features

- 📦 **Full landed cost**: product (FX-converted) + per-unit freight = CIF value; duty on CIF; import VAT on CIF + duty
- 🧾 **VAT-aware**: import VAT recoverable or not; selling prices treated as VAT-inclusive with any sales VAT rate
- ⚖️ **Shared shipments split fairly**: one container or air shipment for many SKUs, freight split by `weight`, `volume`, `chargeable` weight (larger of actual and volumetric, divisor configurable), purchase `value` or `quantity`
- 🛒 **Platform fees**: commission %, payment %, fixed fee per order, per platform
- 💸 **Real unit cost**: plus other costs, ad cost per unit and a loss / returns provision
- 🎯 **Pricing answers**: profit, margin, ROI, **break-even price** and **price for your target margin** (solved exactly, tested)
- 🚦 **Status per SKU**: `OK`, `LOW` (under your minimum margin) or `LOSS`
- 🌍 **No hard-coded rates**: every duty, VAT and FX rate comes from your own `settings.toml`
- 🧮 **Decimal math** (no float rounding drift); CSV in, CSV / JSON / table out; usable as a Python library

## Quick start

```bash
pip install git+https://github.com/purkat0301-sys/landed-cost
landed-cost quick --price 25 --cost 9 --freight 300 --qty 200 --duty 10% --import-vat 12% --fee 15%
landed-cost batch skus.csv --settings settings.toml -o results.csv
```

The `quick` command above prints (real output):

```text
landed            12.94
profit            8.31
margin            33.3%
break even price  15.22
target price      21.56
```

## How it works

```mermaid
flowchart LR
    A[purchase price x FX] --> C[CIF value]
    B[freight / quantity x FX] --> C
    C --> D[duty = CIF x rate]
    C --> E[import VAT = CIF + duty x rate]
    D & E --> F[landed cost]
    F --> G[+ other, ads, loss provision = unit cost]
    H[price / 1 + sales VAT] --> I[net revenue]
    J[price x fee % + fixed fee] --> K[fees]
    G & I & K --> L[profit, margin, ROI,<br/>break-even, target price]
```

Every formula is written out at the top of [`core.py`](src/landed_cost/core.py). Break-even and target prices are solved in closed form and the tests check that plugging them back in gives exactly zero profit and exactly the target margin.

| Input file | What goes in it |
|---|---|
| [`settings.toml`](examples/settings.toml) | base currency, FX rates, duty and import VAT per category, fees per platform, sales VAT, target and minimum margin |
| [`skus.csv`](examples/skus.csv) | one row per SKU: quantity, purchase price and currency, shipment freight, category, platform, optional duty override, other / ad cost, loss rate, selling price, optional target margin |
| [`shared_shipment.csv`](examples/shared_shipment.csv) | SKUs that share a shipment: a `shipment` id from `[shipments.<id>]` in `settings.toml`, plus per-unit `weight_kg` and / or `volume_m3` |

Shared shipment: `landed-cost batch examples/shared_shipment.csv --settings examples/settings.toml`. Each line gets `shipment freight x its share / its quantity`, where its share is its basis (for example weight per unit x quantity) over the shipment total. A missing weight or volume stops that shipment with an error instead of guessing; other lines still run.

## Use it from Python

```python
from landed_cost import Settings, Sku, calculate
r = calculate(Sku(sku="A", price=24.99, purchase_price=9), Settings())
print(r.profit, r.margin, r.status)   # 15.99 0.6398... OK
```

Plain numbers, strings like `"12%"` and `Decimal` all work; floats are converted through their decimal text.

## Compared with the usual options

There is no widely used open-source landed-cost library; most calculators are single-page web forms such as [CristianBarreto08/landed-cost-calculator](https://github.com/CristianBarreto08/landed-cost-calculator) or spreadsheets. This project was built from scratch.

| | landed-cost | Typical web calculator | Spreadsheet |
|---|---|---|---|
| Many SKUs at once | ✅ CSV batch | ❌ one at a time | ✅ |
| Duty + import VAT on CIF | ✅ | varies | if built correctly |
| Platform + payment + fixed fees | ✅ | varies | if built correctly |
| Break-even and target price solved exactly | ✅ tested | rarely | goal-seek by hand |
| Scriptable / CI / API use | ✅ | ❌ | ❌ |
| Visual, no install | ❌ | ✅ | ✅ |

Get the spreadsheet:

- Free: [Landed Cost Quick Check](https://purkat.gumroad.com/l/cbckzg) (10 SKUs). The file is free; enter $0 at checkout. LibreOffice-tested; Excel/Google Sheets not yet verified.
- Paid: *[Landed Cost & Profit Calculator for Importers](https://purkat.gumroad.com/l/hcboye)* ($12.99, 60 SKUs and a dashboard), also in the [set of 3](https://purkat.gumroad.com/l/klgdrt) ($18.99). Built and tested in LibreOffice; not yet opened in real Excel or Google Sheets.

This command-line tool is free and complete without them.

## FAQ

**Where do I get duty and VAT rates?** From your customs authority's tariff for your product code. The tool deliberately ships no rates, because they change and depend on the product.

**Is duty always calculated on CIF?** Many countries use CIF; some use FOB or add insurance. If yours differs, put the difference into the duty rate or `other_cost` and open an issue.

**Is this tax advice?** No. It is a calculator. Check rates and rules with your customs broker or accountant.

## Limitations

- Duty basis is CIF only; excise, anti-dumping duties and minimum duties are not modelled.
- Freight in a row's own `freight` column is split evenly per unit of that row; use a shared shipment for a weight, volume, chargeable-weight or value split. Insurance and other shipment-level costs are not split yet (put them into the shipment freight or `other_cost`).
- Not on PyPI yet; install from GitHub.

## Roadmap

See [ROADMAP.md](ROADMAP.md): FOB basis and insurance, what-if price tables, XLSX report.

## Related tools

By the same author: [reorder-point](https://github.com/purkat0301-sys/reorder-point) (when and how much to reorder) ·
[csv-rescue](https://github.com/purkat0301-sys/csv-rescue) (clean supplier CSV exports) ·
[recon-kit](https://github.com/purkat0301-sys/recon-kit)

## Contributing

Issues and pull requests are welcome. `pip install -e '.[dev]' && pytest`. Any change to a formula needs a hand-calculated test.

## License

[MIT](LICENSE)
