-- Older writers can omit currency. Existing rows also read as INR.
ALTER TABLE orders ADD COLUMN currency TEXT NOT NULL DEFAULT 'INR';
