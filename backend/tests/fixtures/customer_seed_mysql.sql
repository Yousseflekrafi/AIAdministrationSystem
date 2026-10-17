INSERT INTO users (name, email, country, plan, status, created_at) VALUES
  ('John Smith', 'john.smith@example.com', 'Morocco', 'pro', 'active', '2026-09-01 10:00:00'),
  ('Sarah Martin', 'sarah.martin@example.com', 'France', 'free', 'active', '2026-09-02 10:00:00'),
  ('Youssef Benali', 'youssef.benali@example.com', 'Morocco', 'pro', 'inactive', '2026-09-03 10:00:00'),
  ('Emma Garcia', 'emma.garcia@example.com', 'Spain', 'starter', 'active', '2026-10-04 10:00:00'),
  ('Omar Haddad', 'omar.haddad@example.com', 'Morocco', 'enterprise', 'active', '2026-10-05 10:00:00');
INSERT INTO products (name, sku, category, price, stock, active) VALUES
  ('Wireless Keyboard', 'SKU-000001', 'Electronics', 49.90, 100, TRUE),
  ('Ergonomic Chair', 'SKU-000002', 'Furniture', 299.00, 12, TRUE),
  ('Smart Lamp', 'SKU-000003', 'Office', 35.50, 0, FALSE);
INSERT INTO orders (user_id, product_id, quantity, total_amount, status, country) VALUES
  (1, 1, 2, 99.80, 'paid', 'Morocco'),
  (2, 2, 1, 299.00, 'shipped', 'France'),
  (3, 1, 1, 49.90, 'pending', 'Morocco');
INSERT INTO payments (order_id, amount, currency, card_last4) VALUES (1, 99.80, 'MAD', '4242');
