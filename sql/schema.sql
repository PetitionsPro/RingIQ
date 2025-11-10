CREATE TABLE "users" (
  "id" uuid PRIMARY KEY,
  "email" text UNIQUE NOT NULL,
  "name" text,
  "phone" text,
  "is_active" boolean NOT NULL DEFAULT true,
  "profile" jsonb,
  "created_at" timestamptz NOT NULL DEFAULT (now())
);

CREATE TABLE "contractor" (
  "id" uuid PRIMARY KEY,
  "name" text NOT NULL,
  "company_name" text,
  "location" text,
  "address" text,
  "rating" numeric(3,2) DEFAULT 0,
  "meta" jsonb,
  "created_at" timestamptz NOT NULL DEFAULT (now())
);

CREATE TABLE "specializations" (
  "id" text PRIMARY KEY,
  "title" text NOT NULL,
  "category" text,
  "default_params" jsonb,
  "created_at" timestamptz NOT NULL DEFAULT (now())
);

CREATE TABLE "contractor_specialization" (
  "contractor_id" uuid,
  "specialization_id" text,
  "hourly_rate" numeric(12,2),
  "created_at" timestamptz NOT NULL DEFAULT (now()),
  PRIMARY KEY ("contractor_id", "specialization_id")
);

CREATE TABLE "holds" (
  "id" uuid PRIMARY KEY,
  "contractor_id" uuid,
  "user_id" uuid,
  "booking_payload" jsonb,
  "hold_token" text UNIQUE,
  "status" text DEFAULT 'HELD',
  "expires_at" timestamptz,
  "created_at" timestamptz NOT NULL DEFAULT (now())
);

CREATE TABLE "bookings" (
  "id" uuid PRIMARY KEY,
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

CREATE TABLE "idempotency" (
  "id" uuid PRIMARY KEY,
  "idem_key" text UNIQUE,
  "response" jsonb,
  "created_at" timestamptz NOT NULL DEFAULT (now()),
  "expires_at" timestamptz
);

CREATE TABLE "audits" (
  "id" uuid PRIMARY KEY,
  "trace_id" text,
  "session_id" text,
  "event_type" text,
  "payload" jsonb,
  "created_at" timestamptz NOT NULL DEFAULT (now())
);

CREATE TABLE "sessions" (
  "session_id" text PRIMARY KEY,
  "user_id" uuid,
  "state" jsonb,
  "last_active" timestamptz NOT NULL DEFAULT (now())
);

CREATE INDEX ON "contractor_specialization" ("specialization_id");

ALTER TABLE "contractor_specialization" ADD FOREIGN KEY ("contractor_id") REFERENCES "contractor" ("id");

ALTER TABLE "contractor_specialization" ADD FOREIGN KEY ("specialization_id") REFERENCES "specializations" ("id");

ALTER TABLE "holds" ADD FOREIGN KEY ("contractor_id") REFERENCES "contractor" ("id");

ALTER TABLE "holds" ADD FOREIGN KEY ("user_id") REFERENCES "users" ("id");

ALTER TABLE "bookings" ADD FOREIGN KEY ("contractor_id") REFERENCES "contractor" ("id");

ALTER TABLE "bookings" ADD FOREIGN KEY ("user_id") REFERENCES "users" ("id");

ALTER TABLE "bookings" ADD FOREIGN KEY ("specialization_id") REFERENCES "specializations" ("id");

ALTER TABLE "sessions" ADD FOREIGN KEY ("user_id") REFERENCES "users" ("id");
