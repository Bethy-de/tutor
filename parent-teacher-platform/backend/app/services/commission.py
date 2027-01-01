from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal

WEEKS_PER_MONTH = 4
COMMISSION_PERCENT = Decimal("50")
CENT = Decimal("0.01")


@dataclass(frozen=True)
class Commission:
    monthly_payment: Decimal
    commission_amount: Decimal
    teacher_amount: Decimal
    weeks: int = WEEKS_PER_MONTH
    commission_percent: Decimal = COMMISSION_PERCENT


def calculate(hourly_rate: Decimal, hours_per_day: Decimal, days_per_week: int) -> Commission:
    """hourly rate x hours x days x 4 weeks; the platform takes 50%. Children do not multiply the price."""
    rate, hours = Decimal(str(hourly_rate)), Decimal(str(hours_per_day))
    if rate <= 0 or hours <= 0 or not 1 <= days_per_week <= 7:
        raise ValueError("Invalid tutoring terms")
    monthly = (rate * hours * days_per_week * WEEKS_PER_MONTH).quantize(CENT, ROUND_HALF_UP)
    fee = (monthly * COMMISSION_PERCENT / 100).quantize(CENT, ROUND_HALF_UP)
    return Commission(monthly, fee, monthly - fee)
