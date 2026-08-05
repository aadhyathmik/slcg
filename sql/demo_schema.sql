-- Demo schema: a tiny e-commerce DB used for introspection demos and as the
-- target for the adversarial test suite. Nothing here is secret; it exists so
-- the read-only guarantee has something real to protect.

CREATE TABLE customers (
    id          serial PRIMARY KEY,
    email       text NOT NULL UNIQUE,
    full_name   text NOT NULL,
    created_at  timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE orders (
    id           serial PRIMARY KEY,
    customer_id  integer NOT NULL REFERENCES customers(id),
    total_cents  integer NOT NULL CHECK (total_cents >= 0),
    status       text NOT NULL DEFAULT 'pending',
    placed_at    timestamptz NOT NULL DEFAULT now()
);

CREATE INDEX idx_orders_customer ON orders(customer_id);
CREATE INDEX idx_orders_status   ON orders(status);

INSERT INTO customers (email, full_name) VALUES
  ('ada@example.com',  'Ada Lovelace'),
  ('alan@example.com', 'Alan Turing');

INSERT INTO orders (customer_id, total_cents, status) VALUES
  (1, 4999, 'shipped'),
  (1, 1250, 'pending'),
  (2, 8800, 'shipped');
