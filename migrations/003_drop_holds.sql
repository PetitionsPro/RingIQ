-- Drop holds table as HOLD flow is deprecated in the application logic
-- Safe to run multiple times due to IF EXISTS

DROP TABLE IF EXISTS holds CASCADE;
