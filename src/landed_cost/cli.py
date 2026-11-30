from __future__ import annotations

import argparse
import csv
import io
import json
import sys
from pathlib import Path

try:
    import tomllib  # type: ignore[import-not-found]
except ModuleNotFoundError:  # Python 3.10
    import tomli as tomllib  # type: ignore[no-redef]

from . import __version__
from .core import Settings, Sku, allocate_freight, calculate, dec

COLUMNS = ["sku", "landed", "unit_cost", "net_revenue", "fees", "profit", "margin",
           "break_even_price", "target_price", "batch_cost", "batch_profit", "roi", "status"]


def load_settings(path: str | None) -> Settings:
    if not path:
        return Settings()
    data = tomllib.loads(Path(path).read_text(encoding="utf-8"))
    return Settings.from_dict(data)


def fmt(v) -> str:
    if v is None:
        return "n/a"
    return str(v)


def table(rows: list[dict], cols: list[str]) -> str:
    def show(c, v):
        if c in ("margin", "roi") and v not in (None, "n/a"):
            return f"{v * 100:.1f}%"
        return fmt(v)
    data = [[c for c in cols]] + [[show(c, r[c]) for c in cols] for r in rows]
    w = [max(len(row[i]) for row in data) for i in range(len(cols))]
    lines = ["  ".join(cell.rjust(w[i]) if i else cell.ljust(w[i]) for i, cell in enumerate(row)) for row in data]
    lines.insert(1, "  ".join("-" * x for x in w))
    return "\n".join(lines)


def main(argv=None) -> int:
    p = argparse.ArgumentParser(prog="landed-cost", description="Landed cost, profit and pricing for imported products.")
    p.add_argument("--version", action="version", version=__version__)
    sub = p.add_subparsers(dest="cmd", required=True)

    b = sub.add_parser("batch", help="calculate every SKU in a CSV")
    b.add_argument("csv", help="SKU file (see examples/skus.csv), or - for stdin")
    b.add_argument("--settings", help="TOML with FX, categories, platforms, VAT (see examples/settings.toml)")
    b.add_argument("-o", "--output", help="write full results as CSV")
    b.add_argument("--json", action="store_true", help="print JSON instead of a table")

    q = sub.add_parser("quick", help="one product from flags")
    q.add_argument("--price", required=True, help="selling price, VAT-inclusive")
    q.add_argument("--cost", required=True, help="purchase price per unit (base currency unless --currency)")
    q.add_argument("--currency", default="")
    q.add_argument("--qty", default="1")
    q.add_argument("--freight", default="0", help="freight for the whole shipment")
    q.add_argument("--duty", default="0", help="duty rate, e.g. 0.1 or 10%%")
    q.add_argument("--import-vat", default="0", help="import VAT rate, e.g. 12%%")
    q.add_argument("--vat-recoverable", action="store_true")
    q.add_argument("--sales-vat", default="0")
    q.add_argument("--fee", default="0", help="platform + payment fee rate, e.g. 15%%")
    q.add_argument("--fixed-fee", default="0")
    q.add_argument("--other", default="0", help="other cost per unit")
    q.add_argument("--target", default="25%", help="target margin")
    q.add_argument("--fx", action="append", default=[], help="CUR=rate, e.g. CNY=0.14 (repeatable)")
    q.add_argument("--json", action="store_true")
    a = p.parse_args(argv)

    try:
        if a.cmd == "quick":
            s = Settings.from_dict({
                "fx": dict(x.split("=", 1) for x in a.fx),
                "categories": {"default": {"duty_rate": a.duty, "import_vat_rate": a.import_vat}},
                "platforms": {"direct": {"fee_rate": a.fee, "fixed_fee": a.fixed_fee}},
                "import_vat_recoverable": a.vat_recoverable, "sales_vat_rate": a.sales_vat,
                "target_margin": a.target})
            item = Sku(sku="quick", price=dec(a.price), purchase_price=dec(a.cost), quantity=dec(a.qty),
                       purchase_currency=a.currency.upper(), freight=dec(a.freight),
                       freight_currency=a.currency.upper(), other_cost=dec(a.other))
            r = calculate(item, s).rounded()
            if a.json:
                print(json.dumps(r, default=str, indent=2))
            else:
                for k in ("product", "freight", "duty", "import_vat", "landed", "unit_cost", "net_revenue", "fees",
                          "profit", "margin", "break_even_price", "target_price", "status"):
                    v = r[k]
                    if k == "margin" and v is not None:
                        v = f"{v * 100:.1f}%"
                    print(f"{k.replace('_', ' '):<17} {fmt(v)}")
            return 0

        s = load_settings(a.settings)
        text = sys.stdin.read() if a.csv == "-" else Path(a.csv).read_text(encoding="utf-8-sig")
        rows_in = [r for r in csv.DictReader(io.StringIO(text)) if any((v or "").strip() for v in r.values())]
        results, errors = [], []
        parsed: list[tuple[int, Sku]] = []
        for i, row in enumerate(rows_in, start=2):
            try:
                parsed.append((i, Sku.from_row(row)))
            except ValueError as exc:
                errors.append(f"line {i}: {exc}")
        # shared shipments: split freight first; a problem in one shipment skips only its lines
        shipments, bad = {}, set()
        by_ship: dict[str, list[tuple[int, Sku]]] = {}
        for i, it in parsed:
            if it.shipment:
                by_ship.setdefault(it.shipment, []).append((i, it))
        for sid, members in by_ship.items():
            try:
                shipments.update(allocate_freight([it for _, it in members], s))
            except ValueError as exc:
                lines = ", ".join(str(i) for i, _ in members)
                errors.append(f"line(s) {lines}: {exc}")
                bad.update(i for i, _ in members)
        for i, it in parsed:
            if i in bad:
                continue
            try:
                r = calculate(it, s).rounded()
                r["shipment"] = it.shipment
                results.append(r)
            except ValueError as exc:
                errors.append(f"line {i}: {exc}")
        if a.output:
            with open(a.output, "w", newline="", encoding="utf-8") as f:
                w = csv.DictWriter(f, fieldnames=list(results[0].keys()) if results else COLUMNS)
                w.writeheader()
                for r in results:
                    w.writerow({k: fmt(v) for k, v in r.items()})
        if a.json:
            print(json.dumps(results, default=str, indent=2))
        else:
            print(table(results, ["sku", "landed", "unit_cost", "profit", "margin", "break_even_price",
                                  "target_price", "status"]))
            tot_cost = sum(r["batch_cost"] for r in results)
            tot_profit = sum(r["batch_profit"] for r in results)
            print(f"\n{len(results)} SKUs ({s.base_currency}); batch cost {tot_cost}, batch profit {tot_profit}; "
                  f"LOSS: {sum(r['status'] == 'LOSS' for r in results)}, LOW: {sum(r['status'] == 'LOW' for r in results)}")
            for sid, info in shipments.items():
                print(f"shipment {sid}: freight {info['freight'].quantize(dec('0.01'))} {s.base_currency} split by "
                      f"{info['allocate_by']} over {info['lines']} SKU line(s)")
        for e in errors:
            print("error: " + e, file=sys.stderr)
        return 1 if errors else 0
    except (ValueError, OSError, tomllib.TOMLDecodeError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
