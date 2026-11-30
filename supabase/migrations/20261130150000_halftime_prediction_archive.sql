-- Archive des observations et analyses mi-temps FPI.
create table if not exists public.halftime_prediction_archive (
id uuid primary key default gen_random_uuid(), match_key text not null unique,
observed_at timestamptz not null, archived_at timestamptz not null default now(),
home_team text, away_team text,
halftime_home_score integer not null check (halftime_home_score >= 0),
halftime_away_score integer not null check (halftime_away_score >= 0),
context_snapshot jsonb not null, analysis_snapshot jsonb not null,
final_home_score integer check (final_home_score is null or final_home_score >= 0),
final_away_score integer check (final_away_score is null or final_away_score >= 0),
finished_at timestamptz, result_verified boolean not null default false,
verification_source text, verified_at timestamptz, created_at timestamptz not null default now());
create index if not exists halftime_archive_observed_idx on public.halftime_prediction_archive(observed_at);
create index if not exists halftime_archive_unverified_idx on public.halftime_prediction_archive(result_verified, finished_at);
alter table public.halftime_prediction_archive enable row level security;
revoke all on table public.halftime_prediction_archive from anon, authenticated;
grant all on table public.halftime_prediction_archive to service_role;
