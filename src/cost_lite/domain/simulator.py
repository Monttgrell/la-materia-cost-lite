"""Commercial price simulator (RF-07).

Clearly separates gross margin (over sale price) from markup (over unit cost).
Never mutates historical purchase costs.
"""

from __future__ import annotations

from decimal import ROUND_HALF_UP, Decimal

from cost_lite.domain.models import PriceSimulationResult

ZERO = Decimal("0")
ONE = Decimal("1")
HUNDRED = Decimal("100")
PRICE_QUANTUM = Decimal("0.01")
PCT_QUANTUM = Decimal("0.01")


def _q_price(val: Decimal) -> Decimal:
    return val.quantize(PRICE_QUANTUM, rounding=ROUND_HALF_UP)


def _q_pct(val: Decimal) -> Decimal:
    return val.quantize(PCT_QUANTUM, rounding=ROUND_HALF_UP)


def simulate_from_net_price(
    unit_cost_clp: Decimal,
    net_sale_price_clp: Decimal,
) -> PriceSimulationResult:
    """Compute gross profit, gross margin %, and markup % from a net sale price."""
    if unit_cost_clp < ZERO:
        raise ValueError("El costo unitario no puede ser negativo.")
    if net_sale_price_clp < ZERO:
        raise ValueError("El precio de venta neto no puede ser negativo.")

    gross_profit = _q_price(net_sale_price_clp - unit_cost_clp)
    gross_margin_pct: Decimal | None = None
    if net_sale_price_clp > ZERO:
        gross_margin_pct = _q_pct(
            ((net_sale_price_clp - unit_cost_clp) / net_sale_price_clp) * HUNDRED
        )

    markup_pct: Decimal | None = None
    if unit_cost_clp > ZERO:
        markup_pct = _q_pct(((net_sale_price_clp - unit_cost_clp) / unit_cost_clp) * HUNDRED)

    return PriceSimulationResult(
        unit_cost_clp=unit_cost_clp,
        net_sale_price_clp=_q_price(net_sale_price_clp),
        gross_profit_clp=gross_profit,
        gross_margin_percent=gross_margin_pct,
        markup_percent=markup_pct,
        mode="net_price",
    )


def simulate_from_target_margin(
    unit_cost_clp: Decimal,
    target_margin_percent: Decimal,
) -> PriceSimulationResult:
    """Compute suggested net sale price from target gross margin percentage (0 <= m < 100)."""
    if unit_cost_clp < ZERO:
        raise ValueError("El costo unitario no puede ser negativo.")
    if target_margin_percent < ZERO or target_margin_percent >= HUNDRED:
        raise ValueError(
            "El margen objetivo debe ser mayor o igual a 0% y estrictamente menor a 100%."
        )

    margin_ratio = target_margin_percent / HUNDRED
    suggested_price = _q_price(unit_cost_clp / (ONE - margin_ratio))
    gross_profit = _q_price(suggested_price - unit_cost_clp)

    actual_margin_pct: Decimal | None = None
    if suggested_price > ZERO:
        actual_margin_pct = _q_pct(((suggested_price - unit_cost_clp) / suggested_price) * HUNDRED)

    markup_pct: Decimal | None = None
    if unit_cost_clp > ZERO:
        markup_pct = _q_pct(((suggested_price - unit_cost_clp) / unit_cost_clp) * HUNDRED)

    return PriceSimulationResult(
        unit_cost_clp=unit_cost_clp,
        net_sale_price_clp=suggested_price,
        gross_profit_clp=gross_profit,
        gross_margin_percent=actual_margin_pct,
        markup_percent=markup_pct,
        mode="target_margin",
    )


def simulate_from_target_markup(
    unit_cost_clp: Decimal,
    target_markup_percent: Decimal,
) -> PriceSimulationResult:
    """Compute suggested net sale price from target markup percentage (k >= 0)."""
    if unit_cost_clp < ZERO:
        raise ValueError("El costo unitario no puede ser negativo.")
    if target_markup_percent < ZERO:
        raise ValueError("El markup objetivo no puede ser negativo.")

    markup_ratio = target_markup_percent / HUNDRED
    suggested_price = _q_price(unit_cost_clp * (ONE + markup_ratio))
    gross_profit = _q_price(suggested_price - unit_cost_clp)

    gross_margin_pct: Decimal | None = None
    if suggested_price > ZERO:
        gross_margin_pct = _q_pct(((suggested_price - unit_cost_clp) / suggested_price) * HUNDRED)

    actual_markup_pct: Decimal | None = None
    if unit_cost_clp > ZERO:
        actual_markup_pct = _q_pct(((suggested_price - unit_cost_clp) / unit_cost_clp) * HUNDRED)

    return PriceSimulationResult(
        unit_cost_clp=unit_cost_clp,
        net_sale_price_clp=suggested_price,
        gross_profit_clp=gross_profit,
        gross_margin_percent=gross_margin_pct,
        markup_percent=actual_markup_pct,
        mode="target_markup",
    )
