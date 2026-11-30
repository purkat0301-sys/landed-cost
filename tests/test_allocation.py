import json
from decimal import Decimal as D

import pytest

from landed_cost import Settings, Sku, allocate_freight, calculate
from landed_cost.cli import main


def settings(allocate_by, **ship):
    return Settings.from_dict({
        "fx": {"CNY": "0.14"},
        "shipments": {"S1": {"freight": "1000", "currency": "USD", "allocate_by": allocate_by, **ship}}})


def sku(name, qty, price, **kw):
    return Sku(sku=name, price=D(20), purchase_price=D(price), quantity=D(qty), shipment="S1", **kw)


def per_unit(items):
    return {i.sku: i.allocated_freight for i in items}


def test_weight_split_by_line_weight():
    a, b = sku("A", 100, 5, weight_kg=D("2")), sku("B", 300, 5, weight_kg=D("1"))  # 200 kg vs 300 kg
    allocate_freight([a, b], settings("weight"))
    assert per_unit([a, b]) == {"A": D(400) / 100, "B": D(600) / 300}


def test_volume_split():
    a, b = sku("A", 10, 5, volume_m3=D("0.5")), sku("B", 10, 5, volume_m3=D("1.5"))
    allocate_freight([a, b], settings("volume"))
    assert a.allocated_freight * 10 == D(250) and b.allocated_freight * 10 == D(750)


def test_chargeable_uses_larger_of_actual_and_volumetric():
    # A: 10 kg actual, 0.01 m3 -> 1.6667 kg volumetric -> 10 per unit; B: 1 kg, 0.06 m3 -> 10 kg volumetric
    a = sku("A", 1, 5, weight_kg=D("10"), volume_m3=D("0.01"))
    b = sku("B", 1, 5, weight_kg=D("1"), volume_m3=D("0.06"))
    allocate_freight([a, b], settings("chargeable"))
    assert a.allocated_freight == b.allocated_freight == D(500)
    # a different divisor changes the volumetric weight (0.06 m3 / 5000 = 12 kg)
    a2 = sku("A", 1, 5, weight_kg=D("10"), volume_m3=D("0.01"))
    b2 = sku("B", 1, 5, weight_kg=D("1"), volume_m3=D("0.06"))
    allocate_freight([a2, b2], settings("chargeable", volumetric_divisor="5000"))
    assert b2.allocated_freight / a2.allocated_freight == D(12) / D(10)


def test_value_and_quantity_split():
    a, b = sku("A", 10, 1), sku("B", 10, 3)  # value 10 vs 30 (base currency)
    allocate_freight([a, b], settings("value"))
    assert a.allocated_freight * 10 == D(250)
    a, b = sku("A", 10, 1), sku("B", 30, 3)
    allocate_freight([a, b], settings("quantity"))
    assert a.allocated_freight == b.allocated_freight == D(25)


def test_allocated_freight_shares_sum_to_shipment_freight():
    items = [sku("A", 7, 5, weight_kg=D("0.3")), sku("B", 13, 5, weight_kg=D("1.7")), sku("C", 3, 5, weight_kg=D("2.2"))]
    allocate_freight(items, settings("weight"))
    assert sum(i.allocated_freight * i.quantity for i in items).quantize(D("0.000001")) == D(1000)


def test_allocation_flows_into_landed_cost():
    s = Settings.from_dict({"fx": {"CNY": "0.14"},
                            "categories": {"default": {"duty_rate": "10%", "import_vat_rate": "12%"}},
                            "shipments": {"S1": {"freight": "1000", "currency": "USD", "allocate_by": "quantity"}}})
    a = sku("A", 100, 5)
    allocate_freight([a], s)
    r = calculate(a, s)
    assert r.freight == D(10)
    assert r.cif == D(15) and r.duty == D("1.5")


def test_shipment_freight_in_foreign_currency():
    s = Settings.from_dict({"fx": {"CNY": "0.14"},
                            "shipments": {"S1": {"freight": "7000", "currency": "CNY", "allocate_by": "quantity"}}})
    a = sku("A", 98, 5)
    allocate_freight([a], s)
    assert a.allocated_freight == D(980) / 98


@pytest.mark.parametrize("by,kw,msg", [
    ("weight", {}, "weight_kg is empty"),
    ("volume", {"weight_kg": D(1)}, "volume_m3 is empty"),
    ("weight", {"weight_kg": D(-1)}, "must not be negative"),
    ("weight", {"weight_kg": D(0)}, "total weight is 0"),
])
def test_bad_inputs_fail_loudly(by, kw, msg):
    with pytest.raises(ValueError, match=msg):
        allocate_freight([sku("A", 10, 5, **kw)], settings(by))


def test_unknown_shipment_and_basis():
    with pytest.raises(ValueError, match="unknown shipment"):
        allocate_freight([Sku(sku="A", price=D(1), purchase_price=D(1), shipment="nope")], settings("weight"))
    with pytest.raises(ValueError, match="allocate_by must be one of"):
        settings("pallets")


def test_cli_batch_with_shared_shipment(tmp_path, capsys):
    (tmp_path / "s.toml").write_text('[shipments.S1]\nfreight = "600"\nallocate_by = "weight"\n', encoding="utf-8")
    (tmp_path / "skus.csv").write_text(
        "sku,quantity,purchase_price,shipment,weight_kg,price\n"
        "A,100,2,S1,1,10\n"
        "B,100,2,S1,2,10\n"
        "C,10,2,,,10\n", encoding="utf-8")
    assert main(["batch", str(tmp_path / "skus.csv"), "--settings", str(tmp_path / "s.toml"), "--json"]) == 0
    rows = {r["sku"]: r for r in json.loads(capsys.readouterr().out)}
    assert rows["A"]["freight"] == "2.00" and rows["B"]["freight"] == "4.00" and rows["C"]["freight"] == "0.00"
    assert rows["A"]["shipment"] == "S1" and rows["C"]["shipment"] == ""


def test_cli_bad_shipment_skips_only_its_lines(tmp_path, capsys):
    (tmp_path / "s.toml").write_text('[shipments.S1]\nfreight = "600"\nallocate_by = "volume"\n', encoding="utf-8")
    (tmp_path / "skus.csv").write_text(
        "sku,quantity,purchase_price,shipment,weight_kg,price\n"
        "A,100,2,S1,1,10\n"
        "C,10,2,,,10\n", encoding="utf-8")
    assert main(["batch", str(tmp_path / "skus.csv"), "--settings", str(tmp_path / "s.toml")]) == 1
    cap = capsys.readouterr()
    assert "line(s) 2: A: shipment 'S1' is split by volume but volume_m3 is empty" in cap.err
    assert "1 SKUs" in cap.out
