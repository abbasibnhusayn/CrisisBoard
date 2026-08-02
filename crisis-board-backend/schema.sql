-- Crisis Board schema
-- Run this in the Supabase SQL editor (or `psql < schema.sql`) before first boot.
-- Requires the pgcrypto extension for gen_random_uuid().

create extension if not exists pgcrypto;

create table if not exists raw_items (
  id uuid primary key default gen_random_uuid(),
  source text not null,
  source_url text,
  title text,
  body text,
  published_at timestamptz,
  fetched_at timestamptz default now(),
  dedupe_hash text,
  raw_payload jsonb,
  processed boolean default false
);
create index if not exists idx_raw_items_hash on raw_items (dedupe_hash);
create index if not exists idx_raw_items_processed on raw_items (processed);

create table if not exists events (
  id uuid primary key default gen_random_uuid(),
  raw_item_id uuid references raw_items(id),
  timestamp timestamptz default now(),
  country text,
  region text,
  category text,
  severity text,
  confidence float,
  summary text,
  source_name text,
  source_url text,
  ai_model text,
  lat float,
  lon float
);
create index if not exists idx_events_timestamp on events (timestamp desc);
create index if not exists idx_events_category on events (category);

create table if not exists index_snapshots (
  id uuid primary key default gen_random_uuid(),
  index_key text not null,
  value float not null,
  light text not null,
  computed_at timestamptz default now(),
  method text,
  explanation text,
  source_count int default 0
);
create index if not exists idx_snapshots_key_time on index_snapshots (index_key, computed_at desc);

-- Optional: if the database is TimescaleDB-enabled (recommended for this table),
-- convert index_snapshots into a hypertable for fast time-range queries:
-- select create_hypertable('index_snapshots', 'computed_at', if_not_exists => true);

create table if not exists forecast_cache (
  id uuid primary key default gen_random_uuid(),
  topic text not null,
  window text not null,
  generated_at timestamptz default now(),
  confidence float,
  payload jsonb,
  model_ensemble text
);
create index if not exists idx_forecast_topic_window on forecast_cache (topic, window);

create table if not exists alert_subscriptions (
  id uuid primary key default gen_random_uuid(),
  user_id text,
  category text,
  channel text,
  target text,
  created_at timestamptz default now()
);
