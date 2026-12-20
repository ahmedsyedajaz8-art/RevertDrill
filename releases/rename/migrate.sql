-- Deliberate failure. The new queries understand the renamed column.
ALTER TABLE orders ADD COLUMN currency TEXT NOT NULL DEFAULT 'INR';
ALTER TABLE orders RENAME COLUMN total_paise TO amount_paise;
