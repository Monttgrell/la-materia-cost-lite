"""Unit tests for the commercial price simulator (RF-07)."""

from decimal import Decimal

import pytest

from cost_lite.domain import (
    simulate_from_net_price,
    simulate_from_target_margin,
    simulate_from_target_markup,
)


def test_simulate_from_net_price_distinguishes_margin_and_markup() -> None:
    """Cost $1.000, sale price $2.000 => profit $1.000, margin 50%, markup 100%."""
    sim = simulate_from_net_price(Decimal("1000"), Decimal("2000"))
    assert sim.gross_profit_clp == Decimal("1000.00")
    assert sim.gross_margin_percent == Decimal("50.00")
    assert sim.markup_percent == Decimal("100.00")


def test_simulate_from_target_margin() -> None:
    """Cost $2.400 with 40% target margin => price $4.000, profit $1.600, markup 66.67%."""
    sim = simulate_from_target_margin(Decimal("2400"), Decimal("40"))
    assert sim.net_sale_price_clp == Decimal("4000.00")
    assert sim.gross_profit_clp == Decimal("1600.00")
    assert sim.gross_margin_percent == Decimal("40.00")
    assert sim.markup_percent == Decimal("66.67")


def test_simulate_from_target_markup() -> None:
    """Cost $2.400 with 50% target markup => price $3.600, profit $1.200, margin 33.33%."""
    sim = simulate_from_target_markup(Decimal("2400"), Decimal("50"))
    assert sim.net_sale_price_clp == Decimal("3600.00")
    assert sim.gross_profit_clp == Decimal("1200.00")
    assert sim.markup_percent == Decimal("50.00")
    assert sim.gross_margin_percent == Decimal("33.33")


def test_simulator_validation_errors() -> None:
    with pytest.raises(ValueError):
        simulate_from_target_margin(Decimal("1000"), Decimal("100"))
    with pytest.raises(ValueError):
        simulate_from_target_margin(Decimal("1000"), Decimal("-5"))
    with pytest.raises(ValueError):
        simulate_from_target_markup(Decimal("1000"), Decimal("-1"))
    with pytest.raises(ValueError):
        simulate_from_net_price(Decimal("-10"), Decimal("100"))
