CREATE TABLE orders (
    order_id TEXT PRIMARY KEY NOT NULL,
    total_paise INTEGER NOT NULL CHECK (total_paise >= 0)
);
