"""Pure Decimal financial calculation engine (RF-04, RF-05).

This module has zero dependencies on Qt or SQLite.
"""

from __future__ import annotations

from decimal import ROUND_HALF_UP, Decimal, InvalidOperation
from fractions import Fraction

from cost_lite.domain.models import (
    BASE_CURRENCY,
    AllocationMethod,
    CalculationResult,
    ExpenseAllocationBreakdown,
    ExpenseCalculationResult,
    LineCalculationResult,
    PurchaseCalculationInput,
)

CLP_QUANTUM = Decimal("1")
UNIT_COST_QUANTUM = Decimal("0.000001")
EXCHANGE_RATE_QUANTUM = Decimal("0.000001")
HUNDRED = Decimal("100")
ZERO = Decimal("0")
ONE = Decimal("1")


def normalize_currency(currency: str | None) -> str:
    """Normalize currency code to uppercase trimmed string."""
    return (currency or "").strip().upper()


def normalize_unit(unit: str | None) -> str:
    """Normalize unit of measure for compatibility comparison."""
    cleaned = (unit or "").strip().lower()
    return cleaned or "unidad"


def round_clp(value: Decimal) -> Decimal:
    """Round an amount to integer CLP using standard half-up rounding."""
    return value.quantize(CLP_QUANTUM, rounding=ROUND_HALF_UP)


def round_unit_cost(value: Decimal) -> Decimal:
    """Round unit cost keeping 6 decimal places of internal precision."""
    return value.quantize(UNIT_COST_QUANTUM, rounding=ROUND_HALF_UP)


def calculate_exchange_rate(clp_paid: Decimal, foreign_received: Decimal) -> Decimal:
    """Calculate explicit CLP per 1 unit of foreign currency (RF-04)."""
    if not isinstance(clp_paid, Decimal) or not isinstance(foreign_received, Decimal):
        raise ValueError("Los montos deben ser valores Decimal exactos.")
    if clp_paid <= ZERO:
        raise ValueError("El monto pagado en CLP debe ser mayor que cero.")
    if foreign_received <= ZERO:
        raise ValueError("El monto recibido en moneda extranjera debe ser mayor que cero.")
    return (clp_paid / foreign_received).quantize(
        EXCHANGE_RATE_QUANTUM,
        rounding=ROUND_HALF_UP,
    )


def unit_price_from_line_total(line_total: Decimal, quantity: Decimal) -> Decimal:
    """Derive exact high-precision unit price from line total and quantity (RF-02)."""
    if quantity <= ZERO:
        raise ValueError("La cantidad debe ser mayor que cero.")
    if line_total < ZERO:
        raise ValueError("El precio total de la línea no puede ser negativo.")
    return (line_total / quantity).quantize(UNIT_COST_QUANTUM, rounding=ROUND_HALF_UP)


def allocate_largest_remainder(
    total_to_allocate: Decimal,
    bases: list[tuple[int, Decimal]],
    quantum: Decimal = CLP_QUANTUM,
) -> dict[int, Decimal]:
    """Allocate a rounded amount using largest remainder and deterministic line_index tie-break.

    Guarantees exact reconciliation: sum(result.values()) == total_to_allocate.
    """
    if total_to_allocate < ZERO:
        raise ValueError("El monto a distribuir no puede ser negativo.")
    if not bases:
        raise ValueError("No hay líneas elegibles para distribuir el gasto.")

    total_base = sum((b for _, b in bases), ZERO)
    if total_base <= ZERO:
        raise ValueError("La suma de las bases de prorrateo debe ser mayor que cero.")

    if total_to_allocate == ZERO:
        return {idx: ZERO for idx, _ in bases}

    # Express total_to_allocate in integer units of `quantum`.
    units_exact = Fraction(total_to_allocate) / Fraction(quantum)
    if units_exact.denominator != 1:
        raise ValueError("El monto a distribuir debe estar previamente redondeado al quantum.")
    total_units = units_exact.numerator

    total_base_frac = Fraction(total_base)
    floors: dict[int, int] = {}
    remainders: list[tuple[Fraction, int]] = []

    for line_index, base_val in bases:
        if base_val < ZERO:
            raise ValueError("Las bases de prorrateo no pueden ser negativas.")
        exact_units = Fraction(total_units) * Fraction(base_val) / total_base_frac
        floor_units = exact_units.numerator // exact_units.denominator
        remainder = exact_units - floor_units
        floors[line_index] = floor_units
        remainders.append((remainder, line_index))

    assigned_units = sum(floors.values())
    deficit = total_units - assigned_units

    # Sort descending by exact rational remainder, ascending by line_index for determinism.
    remainders.sort(key=lambda item: (-item[0], item[1]))
    for i in range(deficit):
        _, target_idx = remainders[i]
        floors[target_idx] += 1

    return {idx: Decimal(units) * quantum for idx, units in floors.items()}


def _resolve_exchange_rate(
    item_currency: str,
    item_rate: Decimal | None,
    default_currency: str,
    default_rate: Decimal,
    context_label: str,
    errors: list[str],
) -> Decimal | None:
    """Validate and resolve the CLP exchange rate for a line or expense."""
    if not item_currency:
        errors.append(f"{context_label}: debe indicar una moneda válida.")
        return None
    if item_currency == BASE_CURRENCY:
        if item_rate is not None and item_rate != ONE:
            errors.append(f"{context_label}: el tipo de cambio para CLP debe ser 1.")
            return None
        return ONE

    rate = item_rate
    if rate is None:
        if item_currency == default_currency:
            rate = default_rate
        else:
            errors.append(
                f"{context_label}: falta el tipo de cambio para la moneda {item_currency}."
            )
            return None

    if rate <= ZERO:
        errors.append(
            f"{context_label}: el tipo de cambio ({item_currency}) debe ser mayor que cero."
        )
        return None
    return rate


def calculate_purchase(calc_input: PurchaseCalculationInput) -> CalculationResult:
    """Validate all inputs and calculate landed costs for every line and expense."""
    errors: list[str] = []
    warnings: list[str] = []

    default_currency = normalize_currency(calc_input.default_currency)
    default_rate = calc_input.default_exchange_rate

    if not default_currency:
        errors.append("Debe definir una moneda principal para la compra.")
    elif default_currency == BASE_CURRENCY:
        if default_rate != ONE:
            errors.append("Para moneda principal CLP, el tipo de cambio general debe ser 1.")
    else:
        if default_rate is None or default_rate <= ZERO:
            errors.append(
                f"El tipo de cambio general para {default_currency} debe ser mayor que cero."
            )

    if not calc_input.lines:
        errors.append("Debe registrar al menos un producto para calcular costos.")

    # 1. Validate and convert product lines.
    prepared_lines: list[dict] = []
    seen_line_indices: set[int] = set()
    for pos, line in enumerate(calc_input.lines):
        label = f"Producto #{pos + 1} ({line.product_name.strip() or 'sin nombre'})"
        if line.line_index in seen_line_indices:
            errors.append(f"{label}: índice de línea duplicado ({line.line_index}).")
        seen_line_indices.add(line.line_index)

        if not line.product_name or not line.product_name.strip():
            errors.append(f"Producto #{pos + 1}: el nombre del producto es obligatorio.")

        if line.quantity is None or line.quantity <= ZERO:
            errors.append(f"{label}: la cantidad debe ser mayor que cero.")

        if line.unit_price is None or line.unit_price < ZERO:
            errors.append(f"{label}: el precio unitario no puede ser negativo.")

        if line.unit_weight is not None and line.unit_weight < ZERO:
            errors.append(f"{label}: el peso unitario no puede ser negativo.")

        if line.unit_volume is not None and line.unit_volume < ZERO:
            errors.append(f"{label}: el volumen unitario no puede ser negativo.")

        line_currency = normalize_currency(line.currency) or default_currency
        resolved_rate = _resolve_exchange_rate(
            item_currency=line_currency,
            item_rate=line.exchange_rate,
            default_currency=default_currency,
            default_rate=default_rate,
            context_label=label,
            errors=errors,
        )

        if (
            resolved_rate is not None
            and line.quantity is not None
            and line.quantity > ZERO
            and line.unit_price is not None
            and line.unit_price >= ZERO
        ):
            subtotal_original = line.quantity * line.unit_price
            raw_subtotal_clp = subtotal_original * resolved_rate
            subtotal_clp = round_clp(raw_subtotal_clp)
            prepared_lines.append(
                {
                    "input": line,
                    "currency": line_currency,
                    "rate": resolved_rate,
                    "unit_norm": normalize_unit(line.unit),
                    "subtotal_original": subtotal_original,
                    "raw_subtotal_clp": raw_subtotal_clp,
                    "subtotal_clp": subtotal_clp,
                    "allocated_clp": ZERO,
                    "breakdowns": [],
                }
            )

    # 2. Validate and convert expenses.
    prepared_expenses: list[dict] = []
    for pos, exp in enumerate(calc_input.expenses):
        label = f"Gasto #{pos + 1} ({exp.category.strip() or 'sin categoría'})"
        if not exp.category or not exp.category.strip():
            errors.append(f"Gasto #{pos + 1}: la categoría del gasto es obligatoria.")

        if exp.amount is None or exp.amount < ZERO:
            errors.append(f"{label}: el monto no puede ser negativo.")

        if (
            exp.imputable_percent is None
            or exp.imputable_percent < ZERO
            or exp.imputable_percent > HUNDRED
        ):
            errors.append(f"{label}: el porcentaje imputable debe estar entre 0% y 100%.")

        exp_currency = normalize_currency(exp.currency) or default_currency
        resolved_rate = _resolve_exchange_rate(
            item_currency=exp_currency,
            item_rate=exp.exchange_rate,
            default_currency=default_currency,
            default_rate=default_rate,
            context_label=label,
            errors=errors,
        )

        raw_method = exp.allocation_method or calc_input.default_allocation_method
        method = AllocationMethod(raw_method)

        if (
            resolved_rate is not None
            and exp.amount is not None
            and exp.amount >= ZERO
            and exp.imputable_percent is not None
            and ZERO <= exp.imputable_percent <= HUNDRED
        ):
            total_clp = round_clp(exp.amount * resolved_rate)
            if exp.included_in_cost and exp.imputable_percent > ZERO:
                imputable_clp = round_clp(
                    exp.amount * resolved_rate * (exp.imputable_percent / HUNDRED)
                )
            else:
                imputable_clp = ZERO

            prepared_expenses.append(
                {
                    "input": exp,
                    "label": label,
                    "currency": exp_currency,
                    "rate": resolved_rate,
                    "total_clp": total_clp,
                    "imputable_clp": imputable_clp,
                    "method": method,
                }
            )

    if errors:
        return CalculationResult(is_valid=False, errors=errors, warnings=warnings)

    # 3. Validate allocation bases for each active imputable expense (and global default if needed).
    methods_to_check: list[tuple[str, AllocationMethod, Decimal]] = [
        (item["label"], item["method"], item["imputable_clp"])
        for item in prepared_expenses
        if item["imputable_clp"] > ZERO
    ]

    # Pre-check unit compatibility and missing weight/volume only when method is actually used.
    line_units = {item["unit_norm"] for item in prepared_lines}
    for exp_label, method, _ in methods_to_check:
        if method is AllocationMethod.QUANTITY and len(line_units) > 1:
            errors.append(
                f"{exp_label}: no se puede prorratear por cantidad porque existen unidades "
                f"incompatibles ({', '.join(sorted(line_units))})."
            )
        elif method is AllocationMethod.WEIGHT:
            missing = [
                item["input"].product_name
                for item in prepared_lines
                if item["input"].unit_weight is None or item["input"].unit_weight <= ZERO
            ]
            if missing:
                errors.append(
                    f"{exp_label}: el prorrateo por peso requiere peso unitario mayor a 0 "
                    f"en todos los productos (faltan en: {', '.join(missing)})."
                )
        elif method is AllocationMethod.VOLUME:
            missing = [
                item["input"].product_name
                for item in prepared_lines
                if item["input"].unit_volume is None or item["input"].unit_volume <= ZERO
            ]
            if missing:
                errors.append(
                    f"{exp_label}: el prorrateo por volumen requiere volumen unitario mayor a 0 "
                    f"en todos los productos (faltan en: {', '.join(missing)})."
                )
        elif method is AllocationMethod.VALUE:
            total_value_base = sum((item["subtotal_clp"] for item in prepared_lines), ZERO)
            if total_value_base <= ZERO:
                errors.append(
                    f"{exp_label}: no se puede prorratear por valor porque el total de "
                    "mercancías en CLP es 0."
                )

    # Deduplicate errors preserving order
    if errors:
        unique_errors = list(dict.fromkeys(errors))
        return CalculationResult(is_valid=False, errors=unique_errors, warnings=warnings)

    # 4. Perform allocation per imputable expense.
    for exp_item in prepared_expenses:
        imputable_clp: Decimal = exp_item["imputable_clp"]
        method: AllocationMethod = exp_item["method"]
        exp_in = exp_item["input"]

        if imputable_clp == ZERO:
            continue

        bases: list[tuple[int, Decimal]] = []
        for line_item in prepared_lines:
            line_in = line_item["input"]
            if method is AllocationMethod.VALUE:
                base_val = line_item["subtotal_clp"]
            elif method is AllocationMethod.QUANTITY:
                base_val = line_in.quantity
            elif method is AllocationMethod.WEIGHT:
                assert line_in.unit_weight is not None
                base_val = line_in.quantity * line_in.unit_weight
            elif method is AllocationMethod.VOLUME:
                assert line_in.unit_volume is not None
                base_val = line_in.quantity * line_in.unit_volume
            else:  # pragma: no cover - exhaustive enum
                raise ValueError(f"Método de prorrateo no soportado: {method}")
            bases.append((line_in.line_index, base_val))

        allocations = allocate_largest_remainder(imputable_clp, bases, quantum=CLP_QUANTUM)

        for line_item in prepared_lines:
            idx = line_item["input"].line_index
            alloc = allocations[idx]
            line_item["allocated_clp"] += alloc
            line_item["breakdowns"].append(
                ExpenseAllocationBreakdown(
                    expense_index=exp_in.expense_index,
                    category=exp_in.category.strip(),
                    description=exp_in.description.strip(),
                    allocation_method=method,
                    allocated_clp=alloc,
                )
            )

    # 5. Build final results and verify exact reconciliation.
    line_results: list[LineCalculationResult] = []
    for line_item in prepared_lines:
        line_in = line_item["input"]
        total_cost = line_item["subtotal_clp"] + line_item["allocated_clp"]
        unit_cost = round_unit_cost(total_cost / line_in.quantity)
        line_results.append(
            LineCalculationResult(
                line_index=line_in.line_index,
                line_id=line_in.line_id,
                product_id=line_in.product_id,
                product_name=line_in.product_name.strip(),
                quantity=line_in.quantity,
                unit=line_item["unit_norm"],
                unit_price_original=line_in.unit_price,
                currency=line_item["currency"],
                exchange_rate=line_item["rate"],
                subtotal_original=line_item["subtotal_original"],
                subtotal_clp=line_item["subtotal_clp"],
                allocated_expenses_clp=line_item["allocated_clp"],
                total_cost_clp=total_cost,
                unit_cost_clp=unit_cost,
                expense_breakdowns=line_item["breakdowns"],
            )
        )

    expense_results: list[ExpenseCalculationResult] = []
    for exp_item in prepared_expenses:
        exp_in = exp_item["input"]
        expense_results.append(
            ExpenseCalculationResult(
                expense_index=exp_in.expense_index,
                expense_id=exp_in.expense_id,
                category=exp_in.category.strip(),
                description=exp_in.description.strip(),
                original_amount=exp_in.amount,
                currency=exp_item["currency"],
                exchange_rate=exp_item["rate"],
                total_clp=exp_item["total_clp"],
                included_in_cost=exp_in.included_in_cost,
                imputable_percent=exp_in.imputable_percent,
                imputable_clp=exp_item["imputable_clp"],
                allocation_method=exp_item["method"],
            )
        )

    total_products_clp = sum((r.subtotal_clp for r in line_results), ZERO)
    total_expenses_clp = sum((e.total_clp for e in expense_results), ZERO)
    total_imputable_clp = sum((e.imputable_clp for e in expense_results), ZERO)
    total_excluded_clp = total_expenses_clp - total_imputable_clp
    total_acquisition_clp = total_products_clp + total_imputable_clp

    # Sanity assertion: exact reconciliation invariant
    assert sum((r.allocated_expenses_clp for r in line_results), ZERO) == total_imputable_clp
    assert sum((r.total_cost_clp for r in line_results), ZERO) == total_acquisition_clp

    return CalculationResult(
        is_valid=True,
        errors=[],
        warnings=warnings,
        total_products_clp=total_products_clp,
        total_expenses_clp=total_expenses_clp,
        total_imputable_expenses_clp=total_imputable_clp,
        total_excluded_expenses_clp=total_excluded_clp,
        total_acquisition_cost_clp=total_acquisition_clp,
        lines=line_results,
        expenses=expense_results,
    )


def parse_decimal(value: str | int | Decimal | None, allow_empty: bool = False) -> Decimal | None:
    """Safely parse user numeric strings (accepting dot or comma decimal separators).

    Never converts through float.
    """
    if value is None:
        return None if allow_empty else _raise_decimal_error("Valor vacío.")
    if isinstance(value, Decimal):
        if not value.is_finite():
            raise ValueError("El número debe ser finito.")
        return value
    if isinstance(value, int) and not isinstance(value, bool):
        return Decimal(value)

    text = str(value).strip()
    if not text:
        if allow_empty:
            return None
        raise ValueError("Valor numérico vacío.")

    # Remove currency symbols and spaces
    cleaned = text.replace("$", "").replace("CLP", "").replace(" ", "").strip()

    # Handle Chilean/ES formatting vs US formatting unambiguously:
    # - Both '.' and ',' present: last separator is decimal, the other is thousands.
    # - Only ',' present: comma is decimal separator (e.g. "0,8" -> "0.8").
    # - Only '.' present: if multiple dots (e.g. "1.000.000"), dots are thousands.
    #   If single dot followed by exactly 3 digits and leading part >=1 digit? Careful:
    #   "1.250" could be 1250 or 1.25! In standard numeric input, single dot is decimal
    #   UNLESS multiple dots exist. To avoid ambiguity, only strip dots when there are 2+ dots
    #   or both dot and comma.
    if "." in cleaned and "," in cleaned:
        if cleaned.rfind(",") > cleaned.rfind("."):
            cleaned = cleaned.replace(".", "").replace(",", ".")
        else:
            cleaned = cleaned.replace(",", "")
    elif "," in cleaned:
        cleaned = cleaned.replace(",", ".")
    elif cleaned.count(".") > 1:
        cleaned = cleaned.replace(".", "")

    try:
        dec = Decimal(cleaned)
    except InvalidOperation as exc:
        raise ValueError(f"Valor numérico inválido: '{value}'.") from exc

    if not dec.is_finite():
        raise ValueError(f"Valor numérico no finito: '{value}'.")
    return dec


def _raise_decimal_error(message: str) -> Decimal:
    raise ValueError(message)
