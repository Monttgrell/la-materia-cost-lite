"""Domain models and constants for La Matería Cost Lite."""

from __future__ import annotations

from dataclasses import dataclass, field
from decimal import Decimal
from enum import StrEnum

BASE_CURRENCY = "CLP"
DEFAULT_CURRENCIES: tuple[str, ...] = ("CLP", "ARS", "USD")

DIRECT_EXPENSE_CATEGORIES: tuple[str, ...] = (
    "Bencina / combustible",
    "Peajes",
    "Alojamiento",
    "Alimentación",
    "Estacionamiento",
    "Transporte",
    "Aduanas",
    "Otros",
)

IMPORT_EXPENSE_CATEGORIES: tuple[str, ...] = (
    "Flete",
    "Seguro",
    "Aduanas",
    "Impuestos",
    "Transporte",
    "Otros",
)


class PurchaseType(StrEnum):
    """Supported purchase operation modes (RF-01)."""

    DIRECT = "direct"
    IMPORT = "import"

    @property
    def label_es(self) -> str:
        if self is PurchaseType.DIRECT:
            return "Compra directa / Viaje"
        return "Importación externa"

    @property
    def expense_categories(self) -> tuple[str, ...]:
        if self is PurchaseType.DIRECT:
            return DIRECT_EXPENSE_CATEGORIES
        return IMPORT_EXPENSE_CATEGORIES


class AllocationMethod(StrEnum):
    """Supported expense allocation bases (RF-05)."""

    VALUE = "value"
    QUANTITY = "quantity"
    WEIGHT = "weight"
    VOLUME = "volume"

    @property
    def label_es(self) -> str:
        labels = {
            AllocationMethod.VALUE: "Valor de adquisición",
            AllocationMethod.QUANTITY: "Cantidad de unidades",
            AllocationMethod.WEIGHT: "Peso total",
            AllocationMethod.VOLUME: "Volumen total",
        }
        return labels[self]


@dataclass(frozen=True)
class PurchaseLineInput:
    """Single product line input for financial calculation."""

    line_index: int
    product_name: str
    quantity: Decimal
    unit_price: Decimal
    currency: str = BASE_CURRENCY
    exchange_rate: Decimal | None = None
    unit: str = "unidad"
    line_id: str | None = None
    product_id: str | None = None
    sku: str | None = None
    supplier: str | None = None
    category: str | None = None
    unit_weight: Decimal | None = None
    unit_volume: Decimal | None = None
    notes: str = ""


@dataclass(frozen=True)
class ExpenseInput:
    """Single expense input associated with a purchase."""

    expense_index: int
    category: str
    amount: Decimal
    currency: str = BASE_CURRENCY
    exchange_rate: Decimal | None = None
    description: str = ""
    included_in_cost: bool = True
    imputable_percent: Decimal = Decimal("100")
    allocation_method: AllocationMethod | None = None
    expense_id: str | None = None


@dataclass(frozen=True)
class PurchaseCalculationInput:
    """Complete input bundle for calculating landed product costs."""

    purchase_type: PurchaseType
    default_currency: str = BASE_CURRENCY
    default_exchange_rate: Decimal = Decimal("1")
    default_allocation_method: AllocationMethod = AllocationMethod.VALUE
    lines: list[PurchaseLineInput] = field(default_factory=list)
    expenses: list[ExpenseInput] = field(default_factory=list)


@dataclass(frozen=True)
class ExpenseAllocationBreakdown:
    """Portion of a specific expense assigned to a specific line."""

    expense_index: int
    category: str
    description: str
    allocation_method: AllocationMethod
    allocated_clp: Decimal


@dataclass(frozen=True)
class ExpenseCalculationResult:
    """Calculated CLP amounts for a single expense."""

    expense_index: int
    expense_id: str | None
    category: str
    description: str
    original_amount: Decimal
    currency: str
    exchange_rate: Decimal
    total_clp: Decimal
    included_in_cost: bool
    imputable_percent: Decimal
    imputable_clp: Decimal
    allocation_method: AllocationMethod


@dataclass(frozen=True)
class LineCalculationResult:
    """Calculated landed cost results for a single product line."""

    line_index: int
    line_id: str | None
    product_id: str | None
    product_name: str
    quantity: Decimal
    unit: str
    unit_price_original: Decimal
    currency: str
    exchange_rate: Decimal
    subtotal_original: Decimal
    subtotal_clp: Decimal
    allocated_expenses_clp: Decimal
    total_cost_clp: Decimal
    unit_cost_clp: Decimal
    expense_breakdowns: list[ExpenseAllocationBreakdown] = field(default_factory=list)


@dataclass(frozen=True)
class CalculationResult:
    """Aggregate result of a purchase cost calculation."""

    is_valid: bool
    errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    total_products_clp: Decimal = Decimal("0")
    total_expenses_clp: Decimal = Decimal("0")
    total_imputable_expenses_clp: Decimal = Decimal("0")
    total_excluded_expenses_clp: Decimal = Decimal("0")
    total_acquisition_cost_clp: Decimal = Decimal("0")
    lines: list[LineCalculationResult] = field(default_factory=list)
    expenses: list[ExpenseCalculationResult] = field(default_factory=list)


@dataclass(frozen=True)
class PriceSimulationResult:
    """Commercial price simulation output (RF-07)."""

    unit_cost_clp: Decimal
    net_sale_price_clp: Decimal
    gross_profit_clp: Decimal
    gross_margin_percent: Decimal | None
    markup_percent: Decimal | None
    mode: str
