-- Enable required extensions
CREATE EXTENSION IF NOT EXISTS btree_gist;
CREATE EXTENSION IF NOT EXISTS "pgcrypto";

-- Users table
CREATE TABLE "users" (
  "id" uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  "email" text UNIQUE NOT NULL,
  "name" text,
  "phone" text,
  "is_active" boolean NOT NULL DEFAULT true,
  "profile" jsonb,
  "created_at" timestamptz NOT NULL DEFAULT (now())
);

-- Contractor table
CREATE TABLE "contractor" (
  "id" uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  "name" text NOT NULL,
  "company_name" text,
  "location" text,
  "address" text,
  "rating" numeric(3,2) DEFAULT 0,
  "meta" jsonb,
  "created_at" timestamptz NOT NULL DEFAULT (now())
);

-- Specializations table
CREATE TABLE "specializations" (
  "id" text PRIMARY KEY,
  "title" text NOT NULL,
  "category" text,
  "default_params" jsonb,
  "created_at" timestamptz NOT NULL DEFAULT (now())
);

-- Contractor specialization junction table
CREATE TABLE "contractor_specialization" (
  "contractor_id" uuid,
  "specialization_id" text,
  "hourly_rate" numeric(12,2),
  "created_at" timestamptz NOT NULL DEFAULT (now()),
  PRIMARY KEY ("contractor_id", "specialization_id")
);

-- Holds table
CREATE TABLE "holds" (
  "id" uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  "contractor_id" uuid,
  "user_id" uuid,
  "booking_payload" jsonb,
  "hold_token" text UNIQUE,
  "status" text DEFAULT 'HELD',
  "expires_at" timestamptz,
  "created_at" timestamptz NOT NULL DEFAULT (now())
);

-- Bookings table
CREATE TABLE "bookings" (
  "id" uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  "booking_ref" text UNIQUE,
  "contractor_id" uuid,
  "user_id" uuid,
  "specialization_id" text,
  "payload" jsonb,
  "amount" numeric(12,2),
  "currency" text DEFAULT 'USD',
  "status" text DEFAULT 'PENDING',
  "start_ts" timestamptz,
  "end_ts" timestamptz,
  "created_at" timestamptz NOT NULL DEFAULT (now()),
  "updated_at" timestamptz NOT NULL DEFAULT (now())
);

-- Idempotency table
CREATE TABLE "idempotency" (
  "id" uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  "idem_key" text UNIQUE,
  "response" jsonb,
  "created_at" timestamptz NOT NULL DEFAULT (now()),
  "expires_at" timestamptz
);

-- Audits table
CREATE TABLE "audits" (
  "id" uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  "trace_id" text,
  "session_id" text,
  "event_type" text,
  "payload" jsonb,
  "created_at" timestamptz NOT NULL DEFAULT (now())
);

-- Sessions table
CREATE TABLE "sessions" (
  "session_id" text PRIMARY KEY,
  "user_id" uuid,
  "state" jsonb,
  "last_active" timestamptz NOT NULL DEFAULT (now())
);

-- Indexes
CREATE INDEX ON "contractor_specialization" ("specialization_id");

-- Foreign key constraints
ALTER TABLE "contractor_specialization" ADD FOREIGN KEY ("contractor_id") REFERENCES "contractor" ("id");
ALTER TABLE "contractor_specialization" ADD FOREIGN KEY ("specialization_id") REFERENCES "specializations" ("id");

ALTER TABLE "holds" ADD FOREIGN KEY ("contractor_id") REFERENCES "contractor" ("id");
ALTER TABLE "holds" ADD FOREIGN KEY ("user_id") REFERENCES "users" ("id");

ALTER TABLE "bookings" ADD FOREIGN KEY ("contractor_id") REFERENCES "contractor" ("id");
ALTER TABLE "bookings" ADD FOREIGN KEY ("user_id") REFERENCES "users" ("id");
ALTER TABLE "bookings" ADD FOREIGN KEY ("specialization_id") REFERENCES "specializations" ("id");

ALTER TABLE "sessions" ADD FOREIGN KEY ("user_id") REFERENCES "users" ("id");

-- Exclusion constraint to prevent overlapping bookings for the same contractor
ALTER TABLE "bookings" ADD CONSTRAINT no_overlapping_bookings 
  EXCLUDE USING GIST (contractor_id WITH =, tstzrange(start_ts, end_ts) WITH &&);
