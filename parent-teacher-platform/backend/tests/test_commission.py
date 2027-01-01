from decimal import Decimal

import pytest

from app.core.security import normalize_phone
from app.services.commission import calculate


def test_example_from_the_specification():
    c = calculate(Decimal("300"), Decimal("2"), 5)
    assert (c.monthly_payment, c.commission_amount, c.teacher_amount) == (12000, 6000, 6000)


def test_rounding_keeps_the_two_halves_equal_to_the_total():
    c = calculate(Decimal("123.45"), Decimal("1.5"), 3)
    assert c.commission_amount + c.teacher_amount == c.monthly_payment == Decimal("2222.10")


@pytest.mark.parametrize("args", [(0, 2, 5), (300, 0, 5), (300, 2, 8), (300, 2, 0)])
def test_invalid_terms(args):
    with pytest.raises(ValueError):
        calculate(*args)


@pytest.mark.parametrize("raw", ["0911223344", "911223344", "+251 911 22 33 44", "251911223344"])
def test_phone_formats(raw):
    assert normalize_phone(raw) == "+251911223344"


def test_bad_phone():
    with pytest.raises(ValueError):
        normalize_phone("12345")
