import csv
import json
from decimal import Decimal as D
from pathlib import Path

import pytest

from landed_cost import Settings, Sku, calculate
from landed_cost.cli import main
from landed_cost.core import Category, Platform, dec

EX = Path(__file__).resolve().parents[1] / "examples"


def settings(**kw):
    s = Settings.from_dict({
        "fx": {"CNY": "0.14"},
        "categories": {"default": {"duty_rate": "5%", "import_vat_rate": "12%"}},
        "platforms": {"direct": {"fee_rate": "12%", "payment_rate": "2%", "fixed_fee": "0.30"}},
        **kw})
    return s


def item(**kw):
    base = dict(sku="A", price=D("24.99"), purchase_price=D("62"), quantity=D(500), purchase_currency="CNY",
                freight=D(4200), freight_currency="CNY", other_cost=D("0.40"), ad_cost=D("1.50"), loss_rate=D("0.02"))
    base.update(kw)
    return Sku(**base)


def test_hand_calculation():
    r = calculate(item(), settings())
    product = D(62) * D("0.14")
    freight = D(4200) * D("0.14") / 500
    cif = product + freight
    duty = cif * D("0.05")
    ivat = (cif + duty) * D("0.12")
    landed = cif + duty + ivat
    uc = landed + D("0.40") + D("1.50") + landed * D("0.02")
    profit = D("24.99") - (D("24.99") * D("0.14") + D("0.30")) - uc
    assert r.landed == landed and r.unit_cost == uc and r.profit == profit
    assert r.status == "OK"


def test_break_even_and_target_are_exact():
    s = settings(sales_vat_rate="20%", target_margin="30%")
    r = calculate(item(), s)
    be = calculate(item(price=r.break_even_price), s)
    assert abs(be.profit) < D("1e-20")
    tp = calculate(item(price=r.target_price), s)
    assert abs(tp.margin - D("0.30")) < D("1e-20")


def test_vat_recoverable_lowers_landed():
    a = calculate(item(), settings())
    b = calculate(item(), settings(import_vat_recoverable=True))
    assert a.landed - b.landed == a.import_vat > 0


def test_duty_override_and_sales_vat():
    r = calculate(item(duty_rate=D("0.08")), settings(sales_vat_rate="12%"))
    assert r.duty_rate == D("0.08")
    assert r.net_revenue == D("24.99") / D("1.12")


def test_status_low_and_loss():
    s = settings(low_margin="50%")
    assert calculate(item(), s).status == "LOW"
    assert calculate(item(price=D(10)), s).status == "LOSS"


def test_impossible_target_returns_none():
    s = settings(target_margin="95%")
    assert calculate(item(), s).target_price is None


def test_errors():
    with pytest.raises(ValueError, match="no FX rate"):
        calculate(item(purchase_currency="EUR"), settings())
    with pytest.raises(ValueError, match="unknown category"):
        calculate(item(category="x"), settings())
    with pytest.raises(ValueError, match="quantity"):
        calculate(item(quantity=D(0)), settings())
    with pytest.raises(ValueError):
        dec("abc")
    assert dec("12%") == D("0.12") and dec(" 1 000 ") == D(1000) and dec("") == 0


def test_from_row_defaults():
    s = Sku.from_row({"sku": "X", "price": "10", "purchase_price": "4"})
    r = calculate(s, Settings())
    assert r.landed == 4 and r.profit == 6 and r.margin == D("0.6")


def test_cli_batch_example(tmp_path, capsys):
    out = tmp_path / "r.csv"
    assert main(["batch", str(EX / "skus.csv"), "--settings", str(EX / "settings.toml"), "-o", str(out)]) == 0
    text = capsys.readouterr().out
    assert "EB-01" in text and "LOSS: 1" in text
    rows = list(csv.DictReader(out.open()))
    assert [r["status"] for r in rows] == ["OK", "OK", "LOSS"]
    assert rows[0]["landed"] == "11.59"


def test_cli_batch_json_and_bad_row(tmp_path, capsys):
    f = tmp_path / "s.csv"
    f.write_text("sku,price,purchase_price,category\nA,10,4,\nB,10,4,nope\n")
    assert main(["batch", str(f), "--json"]) == 1
    captured = capsys.readouterr()
    assert json.loads(captured.out)[0]["profit"] == "6.00"
    assert "unknown category" in captured.err


def test_cli_quick(capsys):
    assert main(["quick", "--price", "25", "--cost", "9", "--freight", "300", "--qty", "200",
                 "--duty", "10%", "--import-vat", "12%", "--fee", "15%"]) == 0
    out = capsys.readouterr().out
    assert "landed            12.94" in out and "break even price  15.22" in out


def test_plain_numbers_are_accepted():
    r = calculate(Sku(sku="A", price=24.99, purchase_price=9), Settings())
    assert r.profit == D("15.99") and r.status == "OK"
    assert Platform(fee_rate=0.1).fee_rate == D("0.1") and Category(duty_rate="5%").duty_rate == D("0.05")
