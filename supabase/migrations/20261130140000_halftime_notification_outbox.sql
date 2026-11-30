-- Outbox idempotent des notifications mi-temps FPI.
-- À appliquer uniquement au projet Supabase dédié à FPI.
create table if not exists public.notification_deliveries (
    id uuid primary key default gen_random_uuid(),
    match_key text not null,
    notification_key text not null,
    status text not null default 'processing'
        check (status in ('processing','sent','failed')),
    attempt_count integer not null default 1 check (attempt_count > 0),
    claimed_at timestamptz not null default now(),
    sent_at timestamptz,
    telegram_message_id text,
    last_error text,
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now(),
    unique (match_key, notification_key)
);

create index if not exists notification_deliveries_status_idx
    on public.notification_deliveries(status, claimed_at);

alter table public.notification_deliveries enable row level security;
revoke all on table public.notification_deliveries from anon, authenticated;
grant all on table public.notification_deliveries to service_role;
