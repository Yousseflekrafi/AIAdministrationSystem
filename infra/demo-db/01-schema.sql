-- Demo "customer" database. It is intentionally separate from AAP's own metadata
-- database and is only ever reached through a configured database connection,
-- exactly like a real customer database.

CREATE TABLE users (
    id          BIGSERIAL PRIMARY KEY,
    name        TEXT        NOT NULL,
    email       TEXT        NOT NULL UNIQUE,
    country     TEXT        NOT NULL,
    plan        TEXT        NOT NULL CHECK (plan IN ('free', 'starter', 'pro', 'enterprise')),
    status      TEXT        NOT NULL CHECK (status IN ('active', 'inactive', 'suspended')),
    created_at  TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX users_country_idx ON users (country);
CREATE INDEX users_plan_idx ON users (plan);
CREATE INDEX users_created_at_idx ON users (created_at);

CREATE TABLE products (
    id          BIGSERIAL PRIMARY KEY,
    name        TEXT          NOT NULL,
    sku         TEXT          NOT NULL UNIQUE,
    category    TEXT          NOT NULL,
    price       NUMERIC(10,2) NOT NULL CHECK (price >= 0),
    stock       INTEGER       NOT NULL DEFAULT 0 CHECK (stock >= 0),
    active      BOOLEAN       NOT NULL DEFAULT true,
    created_at  TIMESTAMPTZ   NOT NULL DEFAULT now()
);
CREATE INDEX products_category_idx ON products (category);

CREATE TABLE orders (
    id            BIGSERIAL PRIMARY KEY,
    user_id       BIGINT        NOT NULL REFERENCES users (id) ON DELETE CASCADE,
    product_id    BIGINT        NOT NULL REFERENCES products (id) ON DELETE RESTRICT,
    quantity      INTEGER       NOT NULL CHECK (quantity > 0),
    total_amount  NUMERIC(12,2) NOT NULL,
    status        TEXT          NOT NULL CHECK (status IN ('pending', 'paid', 'shipped', 'delivered', 'cancelled', 'refunded')),
    country       TEXT          NOT NULL,
    created_at    TIMESTAMPTZ   NOT NULL DEFAULT now()
);
CREATE INDEX orders_user_id_idx ON orders (user_id);
CREATE INDEX orders_product_id_idx ON orders (product_id);
CREATE INDEX orders_status_idx ON orders (status);
CREATE INDEX orders_created_at_idx ON orders (created_at);

-- Sensitive: the default AAP demo configuration forbids this table.
CREATE TABLE payments (
    id            BIGSERIAL PRIMARY KEY,
    order_id      BIGINT        NOT NULL REFERENCES orders (id) ON DELETE CASCADE,
    amount        NUMERIC(12,2) NOT NULL,
    currency      CHAR(3)       NOT NULL,
    method        TEXT          NOT NULL,
    card_last4    CHAR(4),
    status        TEXT          NOT NULL CHECK (status IN ('succeeded', 'failed', 'refunded')),
    processed_at  TIMESTAMPTZ   NOT NULL DEFAULT now()
);
CREATE INDEX payments_order_id_idx ON payments (order_id);

-- Internal: the default AAP demo configuration forbids this table.
CREATE TABLE internal_logs (
    id          BIGSERIAL PRIMARY KEY,
    level       TEXT        NOT NULL,
    message     TEXT        NOT NULL,
    context     JSONB       NOT NULL DEFAULT '{}'::jsonb,
    created_at  TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX internal_logs_created_at_idx ON internal_logs (created_at);
