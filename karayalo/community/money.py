"""Money is stored as whole numbers in the currency's smallest unit, such as paisa or cents."""

from decimal import Decimal

from django.contrib.humanize.templatetags.humanize import intcomma

from .models import Community

NO_DECIMALS = set("BIF CLP DJF GNF ISK JPY KMF KRW PYG RWF UGX VND VUV XAF XOF XPF".split())
THREE_DECIMALS = set("BHD IQD JOD KWD LYD OMR TND".split())


def decimal_places(currency):
    if currency in NO_DECIMALS:
        return 0
    return 3 if currency in THREE_DECIMALS else 2


def to_minor(amount, currency):
    """Decimal("1500.50") in PKR becomes 150050."""
    return int(Decimal(amount).scaleb(decimal_places(currency)))


def to_major(minor, currency):
    """150050 in PKR becomes Decimal("1500.5"), and 150000 becomes Decimal("1500")."""
    amount = Decimal(minor).scaleb(-decimal_places(currency))
    whole = amount.to_integral_value()
    return whole if amount == whole else amount


def format_money(minor, currency):
    community = Community.load()
    label = community.currency_label if currency == community.currency else currency
    amount = to_major(minor, currency)
    if amount != amount.to_integral_value():
        amount = f"{amount:.{decimal_places(currency)}f}"
    return f"{label} {intcomma(amount)}"
