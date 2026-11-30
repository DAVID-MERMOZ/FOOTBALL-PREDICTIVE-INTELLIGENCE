-- Compteur persistant et atomique des appels aux fournisseurs.
create table if not exists public.provider_daily_request_usage (
    provider text not null,
    usage_date date not null,
    request_count integer not null default 0 check (request_count >= 0),
    daily_limit integer not null check (daily_limit > 0),
    updated_at timestamptz not null default now(),
    primary key (provider, usage_date)
);

alter table public.provider_daily_request_usage enable row level security;
revoke all on public.provider_daily_request_usage from anon, authenticated;
grant all on public.provider_daily_request_usage to service_role;
