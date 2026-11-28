"""Landed cost and pricing math. All money uses Decimal; nothing is hard-coded about any country.

Definitions (per unit, in the base currency):
  product      = purchase price x FX rate
  freight      = shipment freight x FX rate / quantity
  cif          = product + freight            (customs value; CIF basis)
  duty         = cif x duty rate
  import_vat   = (cif + duty) x import VAT rate
  landed       = cif + duty + import_vat (import VAT left out when it is recoverable)
  unit_cost    = landed + other costs + ad cost + landed x loss rate
  net_revenue  = selling price / (1 + sales VAT rate)      (price is VAT-inclusive)
  fees         = selling price x (platform % + payment %) + fixed fee
  profit       = net_revenue - fees - unit_cost
  margin       = profit / net_revenue
  break_even   = price where profit = 0
  target_price = price where margin = target margin
"""
from __future__ import annotations

from dataclasses import dataclass, field, asdict
from decimal import Decimal, ROUND_HALF_UP, InvalidOperation

D = Decimal
ZERO = D(0)


def dec(v, name: str = "value") -> Decimal:
    if isinstance(v, Decimal):
        return v
    if v is None or (isinstance(v, str) and not v.strip()):
        return ZERO
    try:
        s = str(v).strip().replace(" ", "").replace("\u00a0", "")
        if s.endswith("%"):
            return D(s[:-1]) / 100
        return D(s)
    except InvalidOperation:
        raise ValueError(f"{name}: not a number: {v!r}") from None


@dataclass
class Category:
    duty_rate: Decimal = ZERO
    import_vat_rate: Decimal = ZERO

    def __post_init__(self):
        self.duty_rate, self.import_vat_rate = dec(self.duty_rate), dec(self.import_vat_rate)


@dataclass
class Platform:
    fee_rate: Decimal = ZERO       # marketplace commission, fraction of price
    payment_rate: Decimal = ZERO   # payment processing, fraction of price
    fixed_fee: Decimal = ZERO      # per order, base currency

    def __post_init__(self):
        self.fee_rate, self.payment_rate, self.fixed_fee = dec(self.fee_rate), dec(self.payment_rate), dec(self.fixed_fee)


@dataclass
class Settings:
    base_currency: str = "USD"
    fx: dict[str, Decimal] = field(default_factory=lambda: {"USD": D(1)})  # 1 unit of X = rate base
    categories: dict[str, Category] = field(default_factory=lambda: {"default": Category()})
    platforms: dict[str, Platform] = field(default_factory=lambda: {"direct": Platform()})
    import_vat_recoverable: bool = False
    sales_vat_rate: Decimal = ZERO
    target_margin: Decimal = D("0.25")
    low_margin: Decimal = D("0.10")

    @classmethod
    def from_dict(cls, d: dict) -> "Settings":
        s = cls()
        s.base_currency = d.get("base_currency", s.base_currency)
        fx = {k: dec(v, f"fx.{k}") for k, v in d.get("fx", {}).items()}
        fx.setdefault(s.base_currency, D(1))
        s.fx = fx
        if "categories" in d:
            s.categories = {k: Category(dec(v.get("duty_rate"), f"{k}.duty_rate"),
                                        dec(v.get("import_vat_rate"), f"{k}.import_vat_rate"))
                            for k, v in d["categories"].items()}
        if "platforms" in d:
            s.platforms = {k: Platform(dec(v.get("fee_rate"), f"{k}.fee_rate"),
                                       dec(v.get("payment_rate"), f"{k}.payment_rate"),
                                       dec(v.get("fixed_fee"), f"{k}.fixed_fee"))
                           for k, v in d["platforms"].items()}
        s.import_vat_recoverable = bool(d.get("import_vat_recoverable", False))
        for k in ("sales_vat_rate", "target_margin", "low_margin"):
            if k in d:
                setattr(s, k, dec(d[k], k))
        return s


@dataclass
class Sku:
    sku: str
    price: Decimal                 # selling price, VAT-inclusive, base currency
    purchase_price: Decimal        # per unit, in purchase_currency
    quantity: Decimal = D(1)
    purchase_currency: str = ""
    freight: Decimal = ZERO        # whole shipment, in freight_currency
    freight_currency: str = ""
    category: str = "default"
    platform: str = "direct"
    duty_rate: Decimal | None = None   # overrides the category
    other_cost: Decimal = ZERO         # per unit, base currency (packaging, 3PL, ...)
    ad_cost: Decimal = ZERO            # per unit, base currency
    loss_rate: Decimal = ZERO          # damage / returns provision, fraction of landed
    target_margin: Decimal | None = None
    name: str = ""

    def __post_init__(self):
        for k in ("price", "purchase_price", "quantity", "freight", "other_cost", "ad_cost", "loss_rate"):
            setattr(self, k, dec(getattr(self, k), k))
        for k in ("duty_rate", "target_margin"):
            if getattr(self, k) is not None:
                setattr(self, k, dec(getattr(self, k), k))

    @classmethod
    def from_row(cls, row: dict) -> "Sku":
        g = lambda k: row.get(k, "")
        return cls(
            sku=g("sku") or "?", name=g("name"),
            price=dec(g("price"), "price"), purchase_price=dec(g("purchase_price"), "purchase_price"),
            quantity=dec(g("quantity") or 1, "quantity"),
            purchase_currency=(g("purchase_currency") or "").upper(),
            freight=dec(g("freight"), "freight"), freight_currency=(g("freight_currency") or "").upper(),
            category=g("category") or "default", platform=g("platform") or "direct",
            duty_rate=dec(g("duty_rate"), "duty_rate") if str(g("duty_rate")).strip() else None,
            other_cost=dec(g("other_cost"), "other_cost"), ad_cost=dec(g("ad_cost"), "ad_cost"),
            loss_rate=dec(g("loss_rate"), "loss_rate"),
            target_margin=dec(g("target_margin"), "target_margin") if str(g("target_margin")).strip() else None,
        )


@dataclass
class Result:
    sku: str
    product: Decimal
    freight: Decimal
    cif: Decimal
    duty_rate: Decimal
    duty: Decimal
    import_vat: Decimal
    landed: Decimal
    unit_cost: Decimal
    net_revenue: Decimal
    fees: Decimal
    profit: Decimal
    margin: Decimal | None
    break_even_price: Decimal | None
    target_price: Decimal | None
    batch_cost: Decimal
    batch_profit: Decimal
    roi: Decimal | None
    status: str

    def rounded(self, places: int = 2) -> dict:
        q = D(1).scaleb(-places)
        out = {}
        for k, v in asdict(self).items():
            if isinstance(v, Decimal):
                if k in ("margin", "roi", "duty_rate"):
                    out[k] = v.quantize(D("0.0001"), ROUND_HALF_UP)
                else:
                    out[k] = v.quantize(q, ROUND_HALF_UP)
            else:
                out[k] = v
        return out


def _fx(s: Settings, cur: str, what: str) -> Decimal:
    cur = cur or s.base_currency
    if cur not in s.fx:
        raise ValueError(f"{what}: no FX rate for {cur!r} (add it under [fx])")
    return s.fx[cur]


def calculate(item: Sku, s: Settings) -> Result:
    if item.quantity <= 0:
        raise ValueError(f"{item.sku}: quantity must be > 0")
    if item.category not in s.categories:
        raise ValueError(f"{item.sku}: unknown category {item.category!r}")
    if item.platform not in s.platforms:
        raise ValueError(f"{item.sku}: unknown platform {item.platform!r}")
    cat, plat = s.categories[item.category], s.platforms[item.platform]
    product = item.purchase_price * _fx(s, item.purchase_currency, item.sku)
    freight = item.freight * _fx(s, item.freight_currency, item.sku) / item.quantity
    cif = product + freight
    duty_rate = item.duty_rate if item.duty_rate is not None else cat.duty_rate
    duty = cif * duty_rate
    import_vat = (cif + duty) * cat.import_vat_rate
    landed = cif + duty + (ZERO if s.import_vat_recoverable else import_vat)
    unit_cost = landed + item.other_cost + item.ad_cost + landed * item.loss_rate
    k = 1 / (1 + s.sales_vat_rate)                  # net revenue per unit of price
    fee_rate = plat.fee_rate + plat.payment_rate
    net_revenue = item.price * k
    fees = item.price * fee_rate + plat.fixed_fee
    profit = net_revenue - fees - unit_cost
    margin = profit / net_revenue if net_revenue else None
    d1 = k - fee_rate
    break_even = (unit_cost + plat.fixed_fee) / d1 if d1 > 0 else None
    tm = item.target_margin if item.target_margin is not None else s.target_margin
    d2 = (1 - tm) * k - fee_rate
    target = (unit_cost + plat.fixed_fee) / d2 if d2 > 0 else None
    batch_cost = unit_cost * item.quantity
    roi = profit / unit_cost if unit_cost else None
    if profit < 0:
        status = "LOSS"
    elif margin is not None and margin < s.low_margin:
        status = "LOW"
    else:
        status = "OK"
    return Result(item.sku, product, freight, cif, duty_rate, duty, import_vat, landed, unit_cost,
                  net_revenue, fees, profit, margin, break_even, target, batch_cost,
                  profit * item.quantity, roi, status)
