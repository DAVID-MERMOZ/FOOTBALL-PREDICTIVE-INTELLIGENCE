-- FPI initial schema. À exécuter uniquement dans un projet Supabase dédié à FPI.
-- RLS et politiques doivent être définies et testées avant toute exposition.
create extension if not exists pgcrypto;

create table if not exists public.data_sources (
 id uuid primary key default gen_random_uuid(),
 code text not null unique,
 category text not null check (category in ('collector','odds','system','manual')),
 provider_name text not null,
 terms_url text,
 licence_notes text,
 enabled boolean not null default false,
 created_at timestamptz not null default now()
);

create table if not exists public.competitions (
 id uuid primary key default gen_random_uuid(),
 source_id uuid references public.data_sources(id),
 external_id text,
 name text not null,
 country text,
 season_label text,
 unique(source_id, external_id)
);

create table if not exists public.teams (
 id uuid primary key default gen_random_uuid(),
 source_id uuid references public.data_sources(id),
 external_id text,
 name text not null,
 country text,
 unique(source_id, external_id)
);

create table if not exists public.players (
 id uuid primary key default gen_random_uuid(),
 source_id uuid references public.data_sources(id),
 external_id text,
 full_name text not null,
 date_of_birth date,
 primary_position text,
 preferred_foot text,
 unique(source_id, external_id)
);

create table if not exists public.matches (
 id uuid primary key default gen_random_uuid(),
 source_id uuid references public.data_sources(id),
 external_id text,
 competition_id uuid references public.competitions(id),
 season_label text,
 home_team_id uuid not null references public.teams(id),
 away_team_id uuid not null references public.teams(id),
 kickoff_at timestamptz not null,
 venue text,
 status text not null default 'scheduled'
  check(status in ('scheduled','live','half_time','finished','postponed','cancelled','abandoned','unknown')),
 home_score integer,
 away_score integer,
 created_at timestamptz not null default now(),
 updated_at timestamptz not null default now(),
 check(home_team_id <> away_team_id),
 unique(source_id, external_id)
);
create index if not exists matches_kickoff_idx on public.matches(kickoff_at);
create index if not exists matches_status_idx on public.matches(status);

create table if not exists public.ingestion_runs (
 id uuid primary key default gen_random_uuid(),
 source_id uuid references public.data_sources(id),
 started_at timestamptz not null default now(),
 finished_at timestamptz,
 status text not null check(status in ('running','success','partial','failed')),
 records_seen integer not null default 0,
 records_written integer not null default 0,
 error_summary text
);

create table if not exists public.raw_payloads (
 id uuid primary key default gen_random_uuid(),
 source_id uuid not null references public.data_sources(id),
 ingestion_run_id uuid references public.ingestion_runs(id),
 resource_type text not null,
 external_id text,
 fetched_at timestamptz not null default now(),
 http_status integer,
 payload jsonb not null,
 payload_hash text
);
create index if not exists raw_payloads_source_time_idx on public.raw_payloads(source_id,fetched_at);

-- Un snapshot par version de composition reçue : les changements sont historisés.
create table if not exists public.lineup_snapshots (
 id uuid primary key default gen_random_uuid(),
 match_id uuid not null references public.matches(id) on delete cascade,
 team_id uuid not null references public.teams(id),
 source_id uuid references public.data_sources(id),
 observed_at timestamptz not null,
 is_confirmed boolean not null default false,
 formation text,
 raw_payload_id uuid references public.raw_payloads(id),
 created_at timestamptz not null default now()
);
create index if not exists lineup_snapshots_match_team_time_idx
 on public.lineup_snapshots(match_id,team_id,observed_at desc);

create table if not exists public.match_lineups (
 id uuid primary key default gen_random_uuid(),
 snapshot_id uuid not null references public.lineup_snapshots(id) on delete cascade,
 player_id uuid references public.players(id),
 player_name_raw text,
 role text not null check(role in ('starter','substitute','unused','unknown')),
 position text,
 shirt_number integer,
 formation_slot text,
 captain boolean not null default false
);
create index if not exists match_lineups_snapshot_idx on public.match_lineups(snapshot_id);

create table if not exists public.player_availability (
 id uuid primary key default gen_random_uuid(),
 match_id uuid not null references public.matches(id) on delete cascade,
 team_id uuid not null references public.teams(id),
 player_id uuid references public.players(id),
 player_name_raw text,
 status text not null check(status in ('injured','suspended','doubtful','available','unknown')),
 reason text,
 expected_return date,
 source_id uuid references public.data_sources(id),
 observed_at timestamptz not null,
 confidence numeric(5,4) check(confidence between 0 and 1),
 raw_payload_id uuid references public.raw_payloads(id)
);
create index if not exists availability_match_idx on public.player_availability(match_id,team_id,observed_at desc);

create table if not exists public.team_tactical_snapshots (
 id uuid primary key default gen_random_uuid(),
 match_id uuid not null references public.matches(id) on delete cascade,
 team_id uuid not null references public.teams(id),
 formation text,
 style_tags jsonb not null default '[]'::jsonb,
 tactical_notes text,
 source_id uuid references public.data_sources(id),
 observed_at timestamptz not null,
 raw_payload_id uuid references public.raw_payloads(id)
);

create table if not exists public.match_statistics (
 id uuid primary key default gen_random_uuid(),
 match_id uuid not null references public.matches(id) on delete cascade,
 team_id uuid not null references public.teams(id),
 period text not null check(period in ('1H','HT','2H','FT','LIVE','OTHER')),
 statistic_key text not null,
 statistic_value numeric,
 value_unit text,
 source_id uuid references public.data_sources(id),
 observed_at timestamptz not null,
 raw_payload_id uuid references public.raw_payloads(id)
);
create index if not exists match_stats_period_idx on public.match_statistics(match_id,period);

create table if not exists public.match_events (
 id uuid primary key default gen_random_uuid(),
 match_id uuid not null references public.matches(id) on delete cascade,
 team_id uuid references public.teams(id),
 player_id uuid references public.players(id),
 event_type text not null,
 match_minute integer,
 added_minute integer,
 event_detail text,
 source_id uuid references public.data_sources(id),
 observed_at timestamptz not null,
 external_event_id text,
 raw_payload_id uuid references public.raw_payloads(id)
);

create table if not exists public.odds_snapshots (
 id uuid primary key default gen_random_uuid(),
 match_id uuid not null references public.matches(id) on delete cascade,
 source_id uuid not null references public.data_sources(id),
 bookmaker_name text,
 market text not null,
 selection text not null,
 decimal_odds numeric(10,4) not null check(decimal_odds > 1),
 is_live boolean not null default false,
 captured_at timestamptz not null,
 raw_payload_id uuid references public.raw_payloads(id)
);
create index if not exists odds_match_time_idx on public.odds_snapshots(match_id,captured_at desc);

create table if not exists public.predictions (
 id uuid primary key default gen_random_uuid(),
 match_id uuid not null references public.matches(id) on delete cascade,
 prediction_type text not null check(prediction_type in ('pre_match','half_time')),
 model_name text not null,
 model_version text not null,
 generated_at timestamptz not null default now(),
 target_market text not null default '1X2',
 probability_home numeric(7,6),
 probability_draw numeric(7,6),
 probability_away numeric(7,6),
 predicted_outcome text,
 confidence numeric(7,6),
 input_snapshot jsonb not null,
 source_ids uuid[] not null default '{}',
 is_published boolean not null default false,
 telegram_message_id text,
 check(probability_home is null or probability_home between 0 and 1),
 check(probability_draw is null or probability_draw between 0 and 1),
 check(probability_away is null or probability_away between 0 and 1)
);
create index if not exists predictions_match_time_idx on public.predictions(match_id,generated_at desc);

create table if not exists public.match_results (
 id uuid primary key default gen_random_uuid(),
 match_id uuid not null unique references public.matches(id) on delete cascade,
 home_score integer not null,
 away_score integer not null,
 half_time_home_score integer,
 half_time_away_score integer,
 verified boolean not null default false,
 verified_at timestamptz,
 verification_source_id uuid references public.data_sources(id),
 verification_notes text,
 fetched_at timestamptz not null default now()
);

create table if not exists public.model_evaluations (
 id uuid primary key default gen_random_uuid(),
 model_name text not null,
 model_version text not null,
 evaluation_type text not null,
 dataset_description text not null,
 sample_size integer not null,
 metrics jsonb not null,
 comparison_model_version text,
 acceptance_criteria jsonb not null,
 passed boolean not null,
 evaluated_at timestamptz not null default now(),
 report_uri text
);

create table if not exists public.learning_gate (
 id smallint primary key default 1 check(id=1),
 required_verified_matches integer not null default 100 check(required_verified_matches=100),
 learning_enabled boolean not null default false,
 enabled_at timestamptz,
 approved_evaluation_id uuid references public.model_evaluations(id),
 updated_at timestamptz not null default now()
);
insert into public.learning_gate(id) values(1) on conflict(id) do nothing;

-- Important : aucune politique RLS n'est créée ici.
-- Avant production : activer RLS sur chaque table, créer des politiques minimales,
-- tester les rôles anon/authenticated/service_role et ne jamais exposer service_role côté client.
