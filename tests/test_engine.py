"""Mandatory and edge-case financial engine tests (RF-04, RF-05)."""

from decimal import Decimal

import pytest

from cost_lite.domain import (
    AllocationMethod,
    ExpenseInput,
    PurchaseCalculationInput,
    PurchaseLineInput,
    PurchaseType,
    allocate_largest_remainder,
    calculate_exchange_rate,
    calculate_purchase,
    parse_decimal,
    unit_price_from_line_total,
)


def test_mandatory_case_1_direct_purchase_clp() -> None:
    """Case 1: Direct purchase in CLP with value-based allocation."""
    calc_input = PurchaseCalculationInput(
        purchase_type=PurchaseType.DIRECT,
        default_currency="CLP",
        default_exchange_rate=Decimal("1"),
        default_allocation_method=AllocationMethod.VALUE,
        lines=[
            PurchaseLineInput(0, "Producto A", Decimal("100"), Decimal("2000"), "CLP"),
            PurchaseLineInput(1, "Producto B", Decimal("50"), Decimal("4000"), "CLP"),
            PurchaseLineInput(2, "Producto C", Decimal("200"), Decimal("500"), "CLP"),
        ],
        expenses=[
            ExpenseInput(0, "Bencina / combustible", Decimal("80000"), "CLP"),
            ExpenseInput(1, "Peajes", Decimal("20000"), "CLP"),
        ],
    )

    result = calculate_purchase(calc_input)

    assert result.is_valid
    assert result.errors == []
    assert result.total_products_clp == Decimal("500000")
    assert result.total_expenses_clp == Decimal("100000")
    assert result.total_imputable_expenses_clp == Decimal("100000")
    assert result.total_acquisition_cost_clp == Decimal("600000")

    line_a, line_b, line_c = result.lines
    assert line_a.allocated_expenses_clp == Decimal("40000")
    assert line_a.total_cost_clp == Decimal("240000")
    assert line_a.unit_cost_clp == Decimal("2400.000000")

    assert line_b.allocated_expenses_clp == Decimal("40000")
    assert line_b.total_cost_clp == Decimal("240000")
    assert line_b.unit_cost_clp == Decimal("4800.000000")

    assert line_c.allocated_expenses_clp == Decimal("20000")
    assert line_c.total_cost_clp == Decimal("120000")
    assert line_c.unit_cost_clp == Decimal("600.000000")


def test_mandatory_case_2_external_import_mixed_allocation() -> None:
    """Case 2: External import in USD with mixed value and quantity allocation."""
    calc_input = PurchaseCalculationInput(
        purchase_type=PurchaseType.IMPORT,
        default_currency="USD",
        default_exchange_rate=Decimal("900"),
        default_allocation_method=AllocationMethod.VALUE,
        lines=[
            PurchaseLineInput(0, "Producto A", Decimal("10"), Decimal("5"), "USD"),
            PurchaseLineInput(1, "Producto B", Decimal("20"), Decimal("10"), "USD"),
        ],
        expenses=[
            ExpenseInput(
                0,
                "Flete",
                Decimal("25000"),
                "CLP",
                allocation_method=AllocationMethod.VALUE,
            ),
            ExpenseInput(
                1,
                "Transporte",
                Decimal("9000"),
                "CLP",
                allocation_method=AllocationMethod.QUANTITY,
            ),
        ],
    )

    result = calculate_purchase(calc_input)

    assert result.is_valid
    assert result.total_products_clp == Decimal("225000")
    assert result.total_imputable_expenses_clp == Decimal("34000")
    assert result.total_acquisition_cost_clp == Decimal("259000")

    line_a, line_b = result.lines
    assert line_a.subtotal_clp == Decimal("45000")
    assert line_a.allocated_expenses_clp == Decimal("8000")
    assert line_a.total_cost_clp == Decimal("53000")
    assert line_a.unit_cost_clp == Decimal("5300.000000")

    assert line_b.subtotal_clp == Decimal("180000")
    assert line_b.allocated_expenses_clp == Decimal("26000")
    assert line_b.total_cost_clp == Decimal("206000")
    assert line_b.unit_cost_clp == Decimal("10300.000000")


def test_mandatory_case_3_foreign_currency_ars_fictitious_rate() -> None:
    """Case 3: Direct purchase in ARS with fictitious rate 0.8 CLP/ARS."""
    calc_input = PurchaseCalculationInput(
        purchase_type=PurchaseType.DIRECT,
        default_currency="ARS",
        default_exchange_rate=Decimal("0.8"),
        default_allocation_method=AllocationMethod.VALUE,
        lines=[
            PurchaseLineInput(0, "Producto ARS", Decimal("10"), Decimal("1000"), "ARS"),
        ],
        expenses=[
            ExpenseInput(0, "Bencina / combustible", Decimal("2000"), "CLP"),
        ],
    )

    result = calculate_purchase(calc_input)

    assert result.is_valid
    assert result.total_products_clp == Decimal("8000")
    assert result.total_acquisition_cost_clp == Decimal("10000")
    assert result.lines[0].unit_cost_clp == Decimal("1000.000000")


def test_excluded_and_partially_imputable_expenses() -> None:
    """Excluded expenses remain in total expenses but do not affect product cost."""
    calc_input = PurchaseCalculationInput(
        purchase_type=PurchaseType.DIRECT,
        lines=[
            PurchaseLineInput(0, "Producto 1", Decimal("10"), Decimal("1000"), "CLP"),
        ],
        expenses=[
            ExpenseInput(
                0,
                "Alimentación",
                Decimal("15000"),
                "CLP",
                included_in_cost=False,
            ),
            ExpenseInput(
                1,
                "Alojamiento",
                Decimal("40000"),
                "CLP",
                included_in_cost=True,
                imputable_percent=Decimal("50"),
            ),
        ],
    )

    result = calculate_purchase(calc_input)

    assert result.is_valid
    assert result.total_expenses_clp == Decimal("55000")
    assert result.total_imputable_expenses_clp == Decimal("20000")
    assert result.total_excluded_expenses_clp == Decimal("35000")
    assert result.total_acquisition_cost_clp == Decimal("30000")
    assert result.lines[0].allocated_expenses_clp == Decimal("20000")
    assert result.lines[0].unit_cost_clp == Decimal("3000.000000")


def test_largest_remainder_rounding_and_deterministic_tiebreak() -> None:
    """Equal remainders must reconcile exactly and break ties deterministically by line_index."""
    alloc = allocate_largest_remainder(
        Decimal("100"),
        [(0, Decimal("1")), (1, Decimal("1")), (2, Decimal("1"))],
    )
    assert alloc == {0: Decimal("34"), 1: Decimal("33"), 2: Decimal("33")}
    assert sum(alloc.values()) == Decimal("100")

    # Unequal remainders: 10 split over 1, 2, 3 => 1.666..., 3.333..., 5.0
    alloc2 = allocate_largest_remainder(
        Decimal("10"),
        [(10, Decimal("1")), (20, Decimal("2")), (30, Decimal("3"))],
    )
    assert alloc2 == {10: Decimal("2"), 20: Decimal("3"), 30: Decimal("5")}
    assert sum(alloc2.values()) == Decimal("10")


def test_rounding_reconciliation_in_full_calculation() -> None:
    """Total allocated expenses across lines always equals total imputable CLP exactly."""
    calc_input = PurchaseCalculationInput(
        purchase_type=PurchaseType.DIRECT,
        lines=[
            PurchaseLineInput(0, "Item 1", Decimal("3"), Decimal("1000"), "CLP"),
            PurchaseLineInput(1, "Item 2", Decimal("3"), Decimal("1000"), "CLP"),
            PurchaseLineInput(2, "Item 3", Decimal("3"), Decimal("1000"), "CLP"),
        ],
        expenses=[
            ExpenseInput(0, "Peajes", Decimal("1001"), "CLP"),
        ],
    )

    result = calculate_purchase(calc_input)

    assert result.is_valid
    allocated = [line.allocated_expenses_clp for line in result.lines]
    assert allocated == [Decimal("334"), Decimal("334"), Decimal("333")]
    assert sum(allocated) == Decimal("1001")
    assert result.total_acquisition_cost_clp == Decimal("10001")


def test_allocation_by_weight_and_volume() -> None:
    """Weight and volume allocation compute bases from quantity * unit_weight/unit_volume."""
    calc_input = PurchaseCalculationInput(
        purchase_type=PurchaseType.IMPORT,
        lines=[
            PurchaseLineInput(
                0,
                "Pesado",
                Decimal("2"),
                Decimal("5000"),
                "CLP",
                unit_weight=Decimal("10"),
                unit_volume=Decimal("0.5"),
            ),
            PurchaseLineInput(
                1,
                "Liviano voluminoso",
                Decimal("4"),
                Decimal("5000"),
                "CLP",
                unit_weight=Decimal("5"),
                unit_volume=Decimal("1.0"),
            ),
        ],
        expenses=[
            # Weight bases: 2*10=20 and 4*5=20 => 50/50 of 10000 => 5000 each
            ExpenseInput(
                0,
                "Flete peso",
                Decimal("10000"),
                "CLP",
                allocation_method=AllocationMethod.WEIGHT,
            ),
            # Volume bases: 2*0.5=1 and 4*1.0=4 => 20/80 of 5000 => 1000 and 4000
            ExpenseInput(
                1,
                "Flete volumen",
                Decimal("5000"),
                "CLP",
                allocation_method=AllocationMethod.VOLUME,
            ),
        ],
    )

    result = calculate_purchase(calc_input)
    assert result.is_valid
    assert result.lines[0].allocated_expenses_clp == Decimal("6000")
    assert result.lines[1].allocated_expenses_clp == Decimal("9000")


def test_missing_weight_or_volume_rejected() -> None:
    """Do not silently replace missing weight/volume when those methods are active."""
    calc_input = PurchaseCalculationInput(
        purchase_type=PurchaseType.IMPORT,
        default_allocation_method=AllocationMethod.WEIGHT,
        lines=[
            PurchaseLineInput(
                0, "Con peso", Decimal("1"), Decimal("1000"), unit_weight=Decimal("2")
            ),
            PurchaseLineInput(1, "Sin peso", Decimal("1"), Decimal("1000"), unit_weight=None),
        ],
        expenses=[ExpenseInput(0, "Flete", Decimal("1000"), "CLP")],
    )
    result = calculate_purchase(calc_input)
    assert not result.is_valid
    assert any("peso" in err.lower() and "sin peso" in err.lower() for err in result.errors)

    calc_vol = PurchaseCalculationInput(
        purchase_type=PurchaseType.IMPORT,
        default_allocation_method=AllocationMethod.VOLUME,
        lines=[
            PurchaseLineInput(0, "Sin volumen", Decimal("1"), Decimal("1000"), unit_volume=None),
        ],
        expenses=[ExpenseInput(0, "Flete", Decimal("1000"), "CLP")],
    )
    result_vol = calculate_purchase(calc_vol)
    assert not result_vol.is_valid
    assert any("volumen" in err.lower() for err in result_vol.errors)


def test_incompatible_units_rejected_for_quantity_allocation() -> None:
    """Quantity allocation must fail when lines have incompatible units."""
    calc_input = PurchaseCalculationInput(
        purchase_type=PurchaseType.DIRECT,
        default_allocation_method=AllocationMethod.QUANTITY,
        lines=[
            PurchaseLineInput(0, "Harina", Decimal("10"), Decimal("1000"), unit="kg"),
            PurchaseLineInput(1, "Botellas", Decimal("5"), Decimal("2000"), unit="unidad"),
        ],
        expenses=[ExpenseInput(0, "Transporte", Decimal("3000"), "CLP")],
    )
    result = calculate_purchase(calc_input)
    assert not result.is_valid
    assert any("incompatibles" in err.lower() for err in result.errors)


def test_invalid_denominators_and_exchange_rates() -> None:
    """Zero value base, non-positive exchange rates, and missing rates must fail."""
    # Zero value base with positive imputable expense
    res_zero_val = calculate_purchase(
        PurchaseCalculationInput(
            purchase_type=PurchaseType.DIRECT,
            lines=[PurchaseLineInput(0, "Muestra gratis", Decimal("5"), Decimal("0"))],
            expenses=[ExpenseInput(0, "Peajes", Decimal("1000"))],
        )
    )
    assert not res_zero_val.is_valid
    assert any("0" in err for err in res_zero_val.errors)

    # Invalid exchange rate <= 0
    res_bad_rate = calculate_purchase(
        PurchaseCalculationInput(
            purchase_type=PurchaseType.IMPORT,
            default_currency="USD",
            default_exchange_rate=Decimal("0"),
            lines=[PurchaseLineInput(0, "Producto", Decimal("1"), Decimal("10"), "USD")],
        )
    )
    assert not res_bad_rate.is_valid
    assert any("tipo de cambio" in err.lower() for err in res_bad_rate.errors)

    # Line in foreign currency different from default without explicit rate
    res_missing_rate = calculate_purchase(
        PurchaseCalculationInput(
            purchase_type=PurchaseType.DIRECT,
            default_currency="CLP",
            default_exchange_rate=Decimal("1"),
            lines=[PurchaseLineInput(0, "Producto", Decimal("1"), Decimal("10"), "EUR", None)],
        )
    )
    assert not res_missing_rate.is_valid
    assert any("eur" in err.lower() for err in res_missing_rate.errors)


def test_multiple_currencies_within_same_purchase() -> None:
    """Purchase with lines and expenses in CLP, USD, and ARS simultaneously."""
    calc_input = PurchaseCalculationInput(
        purchase_type=PurchaseType.DIRECT,
        default_currency="ARS",
        default_exchange_rate=Decimal("0.8"),
        lines=[
            PurchaseLineInput(0, "Prod ARS", Decimal("10"), Decimal("1000"), "ARS"),  # 8,000 CLP
            PurchaseLineInput(
                1,
                "Prod USD",
                Decimal("2"),
                Decimal("10"),
                "USD",
                exchange_rate=Decimal("900"),
            ),  # 18,000 CLP
            PurchaseLineInput(2, "Prod CLP", Decimal("1"), Decimal("14000"), "CLP"),  # 14,000 CLP
        ],
        expenses=[
            ExpenseInput(0, "Peajes", Decimal("2500"), "ARS"),  # 2,000 CLP
            ExpenseInput(
                1,
                "Seguro",
                Decimal("10"),
                "USD",
                exchange_rate=Decimal("900"),
            ),  # 9,000 CLP
            ExpenseInput(2, "Bencina", Decimal("9000"), "CLP"),  # 9,000 CLP
        ],
    )
    # Total products = 40,000 CLP; Total imputable expenses = 20,000 CLP (50% uplift)
    result = calculate_purchase(calc_input)
    assert result.is_valid
    assert result.total_products_clp == Decimal("40000")
    assert result.total_imputable_expenses_clp == Decimal("20000")
    assert result.total_acquisition_cost_clp == Decimal("60000")
    assert result.lines[0].total_cost_clp == Decimal("12000")
    assert result.lines[1].total_cost_clp == Decimal("27000")
    assert result.lines[2].total_cost_clp == Decimal("21000")


def test_exchange_rate_and_line_total_helpers() -> None:
    """Helper functions calculate exact exchange rates and unit prices."""
    rate = calculate_exchange_rate(Decimal("80000"), Decimal("100000"))
    assert rate == Decimal("0.800000")

    with pytest.raises(ValueError):
        calculate_exchange_rate(Decimal("0"), Decimal("100"))
    with pytest.raises(ValueError):
        calculate_exchange_rate(Decimal("100"), Decimal("-5"))

    unit_price = unit_price_from_line_total(Decimal("25000"), Decimal("10"))
    assert unit_price == Decimal("2500.000000")

    assert parse_decimal("0,8") == Decimal("0.8")
    assert parse_decimal("$ 1.250.000,50") == Decimal("1250000.50")
    assert parse_decimal("1,250.50") == Decimal("1250.50")
    assert parse_decimal("", allow_empty=True) is None
