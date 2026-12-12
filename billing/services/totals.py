from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal

ZERO = Decimal("0")
ONE_HUNDRED = Decimal("100")


def _integer_amount(value):
    return int(Decimal(value).quantize(Decimal("1"), rounding=ROUND_HALF_UP))


def line_total(quantity, unit_price):
    return _integer_amount(Decimal(str(quantity)) * Decimal(str(unit_price)))


@dataclass(frozen=True)
class InvoiceTotals:
    subtotal: int
    vat_amount: int
    total: int
    line_subtotals: tuple[int, ...]


def compute_totals(lines, vat_rate=Decimal("18"), vat_enabled=True):
    """Calculate rounded per-line amounts; line vat_rate overrides the invoice rate."""
    subtotals = []
    vat_amount = 0
    for line in lines:
        quantity = line["quantity"] if isinstance(line, dict) else line.quantity
        unit_price = line["unit_price"] if isinstance(line, dict) else line.unit_price
        specific_rate = (
            line.get("vat_rate") if isinstance(line, dict) else getattr(line, "vat_rate", None)
        )
        subtotal = line_total(quantity, unit_price)
        rate = Decimal(str(specific_rate)) if specific_rate is not None else Decimal(str(vat_rate))
        subtotals.append(subtotal)
        if vat_enabled:
            vat_amount += _integer_amount(Decimal(subtotal) * rate / ONE_HUNDRED)
    subtotal = sum(subtotals)
    return InvoiceTotals(subtotal, vat_amount, subtotal + vat_amount, tuple(subtotals))
