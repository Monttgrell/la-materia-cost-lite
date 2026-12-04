-- Migration 001: Initial schema for La Materia Cost Lite (MVP v0.1.0)
PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS products (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    sku TEXT UNIQUE,
    category TEXT NOT NULL DEFAULT '',
    default_supplier TEXT NOT NULL DEFAULT '',
    default_unit TEXT NOT NULL DEFAULT 'unidad',
    default_unit_weight TEXT,
    default_unit_volume TEXT,
    notes TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_products_name ON products(name COLLATE NOCASE);
CREATE INDEX IF NOT EXISTS idx_products_category ON products(category COLLATE NOCASE);

CREATE TABLE IF NOT EXISTS purchases (
    id TEXT PRIMARY KEY,
    purchase_type TEXT NOT NULL CHECK(purchase_type IN ('direct', 'import')),
    name TEXT NOT NULL,
    purchase_date TEXT NOT NULL,
    destination_or_origin TEXT NOT NULL DEFAULT '',
    supplier TEXT NOT NULL DEFAULT '',
    default_currency TEXT NOT NULL DEFAULT 'CLP',
    default_exchange_rate TEXT NOT NULL DEFAULT '1',
    default_allocation_method TEXT NOT NULL DEFAULT 'value'
        CHECK(default_allocation_method IN ('value', 'quantity', 'weight', 'volume')),
    notes TEXT NOT NULL DEFAULT '',
    status TEXT NOT NULL DEFAULT 'saved' CHECK(status IN ('draft', 'saved', 'archived')),
    current_revision INTEGER NOT NULL DEFAULT 1,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_purchases_date ON purchases(purchase_date DESC);
CREATE INDEX IF NOT EXISTS idx_purchases_type ON purchases(purchase_type);
CREATE INDEX IF NOT EXISTS idx_purchases_status ON purchases(status);
CREATE INDEX IF NOT EXISTS idx_purchases_name ON purchases(name COLLATE NOCASE);

CREATE TABLE IF NOT EXISTS purchase_lines (
    id TEXT PRIMARY KEY,
    purchase_id TEXT NOT NULL REFERENCES purchases(id) ON DELETE CASCADE,
    product_id TEXT REFERENCES products(id) ON DELETE SET NULL,
    line_index INTEGER NOT NULL,
    product_name_snapshot TEXT NOT NULL,
    sku_snapshot TEXT,
    category_snapshot TEXT NOT NULL DEFAULT '',
    supplier_snapshot TEXT NOT NULL DEFAULT '',
    quantity TEXT NOT NULL,
    unit TEXT NOT NULL DEFAULT 'unidad',
    unit_price TEXT NOT NULL,
    currency TEXT NOT NULL DEFAULT 'CLP',
    exchange_rate TEXT,
    unit_weight TEXT,
    unit_volume TEXT,
    notes TEXT NOT NULL DEFAULT '',
    UNIQUE(purchase_id, line_index)
);

CREATE INDEX IF NOT EXISTS idx_purchase_lines_purchase ON purchase_lines(purchase_id);
CREATE INDEX IF NOT EXISTS idx_purchase_lines_product ON purchase_lines(product_id);
CREATE INDEX IF NOT EXISTS idx_purchase_lines_name ON purchase_lines(product_name_snapshot COLLATE NOCASE);

CREATE TABLE IF NOT EXISTS expenses (
    id TEXT PRIMARY KEY,
    purchase_id TEXT NOT NULL REFERENCES purchases(id) ON DELETE CASCADE,
    expense_index INTEGER NOT NULL,
    category TEXT NOT NULL,
    amount TEXT NOT NULL,
    currency TEXT NOT NULL DEFAULT 'CLP',
    exchange_rate TEXT,
    description TEXT NOT NULL DEFAULT '',
    included_in_cost INTEGER NOT NULL DEFAULT 1 CHECK(included_in_cost IN (0, 1)),
    imputable_percent TEXT NOT NULL DEFAULT '100',
    allocation_method TEXT
        CHECK(allocation_method IS NULL OR allocation_method IN ('value', 'quantity', 'weight', 'volume')),
    UNIQUE(purchase_id, expense_index)
);

CREATE INDEX IF NOT EXISTS idx_expenses_purchase ON expenses(purchase_id);

CREATE TABLE IF NOT EXISTS calculation_results (
    id TEXT PRIMARY KEY,
    purchase_id TEXT NOT NULL UNIQUE REFERENCES purchases(id) ON DELETE CASCADE,
    revision_number INTEGER NOT NULL,
    total_products_clp TEXT NOT NULL,
    total_expenses_clp TEXT NOT NULL,
    total_imputable_expenses_clp TEXT NOT NULL,
    total_excluded_expenses_clp TEXT NOT NULL,
    total_acquisition_cost_clp TEXT NOT NULL,
    line_results_json TEXT NOT NULL,
    expense_results_json TEXT NOT NULL,
    calculated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS purchase_revisions (
    id TEXT PRIMARY KEY,
    purchase_id TEXT NOT NULL REFERENCES purchases(id) ON DELETE CASCADE,
    revision_number INTEGER NOT NULL,
    change_note TEXT NOT NULL DEFAULT '',
    snapshot_json TEXT NOT NULL,
    created_at TEXT NOT NULL,
    UNIQUE(purchase_id, revision_number)
);

CREATE INDEX IF NOT EXISTS idx_purchase_revisions_purchase ON purchase_revisions(purchase_id, revision_number DESC);

CREATE TABLE IF NOT EXISTS sales_scenarios (
    id TEXT PRIMARY KEY,
    purchase_id TEXT REFERENCES purchases(id) ON DELETE SET NULL,
    product_id TEXT REFERENCES products(id) ON DELETE SET NULL,
    product_name TEXT NOT NULL,
    unit_cost_clp TEXT NOT NULL,
    mode TEXT NOT NULL,
    net_sale_price_clp TEXT NOT NULL,
    gross_profit_clp TEXT NOT NULL,
    gross_margin_percent TEXT,
    markup_percent TEXT,
    notes TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_sales_scenarios_product ON sales_scenarios(product_id);

CREATE TABLE IF NOT EXISTS settings (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
