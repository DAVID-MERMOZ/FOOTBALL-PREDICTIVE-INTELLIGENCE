-- FPI — consolidated initial database setup
-- Generated from the ordered migrations in supabase/migrations/.
-- Run ONLY ONCE in a new, dedicated FPI Supabase project.
-- Do not run on BPI or on a database where any of these migrations were applied.
-- If any statement fails, stop and inspect the database before retrying.


-- ============================================================
-- SOURCE MIGRATION: supabase/migrations/001_initial_schema.sql
-- Apply only once to a brand-new, dedicated FPI Supabase project.
-- ============================================================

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



-- ============================================================
-- SOURCE MIGRATION: supabase/migrations/20261130103000_secure_tables_and_learning_gate.sql
-- Apply only once to a brand-new, dedicated FPI Supabase project.
-- ============================================================

-- FPI: verrouiller l'accès client et empêcher l'activation prématurée de l'apprentissage.
-- Les tables restent accessibles uniquement depuis le backend de confiance jusqu'à
-- l'ajout de politiques RLS explicitement conçues et testées.

do $$
declare
  t text;
begin
  foreach t in array array[
    'data_sources','competitions','teams','players','matches','ingestion_runs',
    'raw_payloads','lineup_snapshots','match_lineups','player_availability',
    'team_tactical_snapshots','match_statistics','match_events','odds_snapshots',
    'predictions','match_results','model_evaluations','learning_gate'
  ]
  loop
    execute format('alter table public.%I enable row level security', t);
    execute format('revoke all on table public.%I from anon, authenticated', t);
    execute format('grant all on table public.%I to service_role', t);
  end loop;
end $$;

create or replace function public.fpi_guard_learning_gate()
returns trigger
language plpgsql
security definer
set search_path = ''
as $$
declare
  verified_count integer;
  evaluation_passed boolean;
  evaluation_sample_size integer;
begin
  if new.learning_enabled is true then
    select count(*) into verified_count
    from public.match_results
    where verified is true;

    if verified_count < 100 then
      raise exception 'FPI learning gate: at least 100 verified completed matches required; found %', verified_count;
    end if;

    if new.approved_evaluation_id is null then
      raise exception 'FPI learning gate: an approved evaluation is required';
    end if;

    select passed, sample_size
      into evaluation_passed, evaluation_sample_size
    from public.model_evaluations
    where id = new.approved_evaluation_id;

    if coalesce(evaluation_passed, false) is not true
       or coalesce(evaluation_sample_size, 0) < 100 then
      raise exception 'FPI learning gate: approved evaluation must pass with sample size >= 100';
    end if;

    if new.enabled_at is null then
      new.enabled_at := now();
    end if;
  else
    new.enabled_at := null;
  end if;

  new.updated_at := now();
  return new;
end;
$$;

drop trigger if exists fpi_learning_gate_guard on public.learning_gate;
create trigger fpi_learning_gate_guard
before insert or update of learning_enabled, approved_evaluation_id
on public.learning_gate
for each row execute function public.fpi_guard_learning_gate();

-- La fonction de garde n'est pas appelable par les rôles clients.
revoke all on function public.fpi_guard_learning_gate() from public, anon, authenticated;
grant execute on function public.fpi_guard_learning_gate() to service_role;



-- ============================================================
-- SOURCE MIGRATION: supabase/migrations/20261130104500_validate_match_team_links_and_results.sql
-- Apply only once to a brand-new, dedicated FPI Supabase project.
-- ============================================================

-- FPI data integrity: teams must belong to the referenced match and verified
-- final results must agree with a finished match record.

create or replace function public.fpi_validate_match_team()
returns trigger
language plpgsql
security definer
set search_path = ''
as $$
declare
  home_id uuid;
  away_id uuid;
begin
  if new.team_id is null then
    return new;
  end if;

  select home_team_id, away_team_id
    into home_id, away_id
  from public.matches
  where id = new.match_id;

  if home_id is null then
    raise exception 'FPI integrity: match % does not exist', new.match_id;
  end if;

  if new.team_id <> home_id and new.team_id <> away_id then
    raise exception 'FPI integrity: team % is not a participant in match %',
      new.team_id, new.match_id;
  end if;

  return new;
end;
$$;

do $$
declare
  t text;
begin
  foreach t in array array[
    'lineup_snapshots','player_availability','team_tactical_snapshots',
    'match_statistics','match_events'
  ]
  loop
    execute format('drop trigger if exists fpi_validate_team_match on public.%I', t);
    execute format(
      'create trigger fpi_validate_team_match before insert or update of match_id, team_id on public.%I for each row execute function public.fpi_validate_match_team()',
      t
    );
  end loop;
end $$;

create or replace function public.fpi_validate_verified_result()
returns trigger
language plpgsql
security definer
set search_path = ''
as $$
declare
  match_status text;
  match_home_score integer;
  match_away_score integer;
begin
  if new.verified is true then
    select status, home_score, away_score
      into match_status, match_home_score, match_away_score
    from public.matches
    where id = new.match_id;

    if match_status is distinct from 'finished' then
      raise exception 'FPI integrity: only finished matches can have verified results';
    end if;

    if match_home_score is distinct from new.home_score
       or match_away_score is distinct from new.away_score then
      raise exception 'FPI integrity: verified result scores must match the match record';
    end if;

    if new.verified_at is null then
      new.verified_at := now();
    end if;
  end if;
  return new;
end;
$$;

drop trigger if exists fpi_validate_verified_result on public.match_results;
create trigger fpi_validate_verified_result
before insert or update of verified, match_id, home_score, away_score
on public.match_results
for each row execute function public.fpi_validate_verified_result();

-- Recreate the learning gate with stricter verified-match counting.
create or replace function public.fpi_guard_learning_gate()
returns trigger
language plpgsql
security definer
set search_path = ''
as $$
declare
  verified_count integer;
  evaluation_passed boolean;
  evaluation_sample_size integer;
begin
  if new.learning_enabled is true then
    select count(*) into verified_count
    from public.match_results r
    join public.matches m on m.id = r.match_id
    where r.verified is true
      and m.status = 'finished';

    if verified_count < 100 then
      raise exception 'FPI learning gate: at least 100 verified finished matches required; found %', verified_count;
    end if;

    if new.approved_evaluation_id is null then
      raise exception 'FPI learning gate: an approved evaluation is required';
    end if;

    select passed, sample_size
      into evaluation_passed, evaluation_sample_size
    from public.model_evaluations
    where id = new.approved_evaluation_id;

    if coalesce(evaluation_passed, false) is not true
       or coalesce(evaluation_sample_size, 0) < 100 then
      raise exception 'FPI learning gate: approved evaluation must pass with sample size >= 100';
    end if;

    if new.enabled_at is null then
      new.enabled_at := now();
    end if;
  else
    new.enabled_at := null;
  end if;

  new.updated_at := now();
  return new;
end;
$$;

revoke all on function public.fpi_validate_match_team() from public, anon, authenticated;
revoke all on function public.fpi_validate_verified_result() from public, anon, authenticated;
revoke all on function public.fpi_guard_learning_gate() from public, anon, authenticated;
grant execute on function public.fpi_validate_match_team() to service_role;
grant execute on function public.fpi_validate_verified_result() to service_role;
grant execute on function public.fpi_guard_learning_gate() to service_role;



-- ============================================================
-- SOURCE MIGRATION: supabase/migrations/20261130140000_halftime_notification_outbox.sql
-- Apply only once to a brand-new, dedicated FPI Supabase project.
-- ============================================================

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



-- ============================================================
-- SOURCE MIGRATION: supabase/migrations/20261130150000_halftime_prediction_archive.sql
-- Apply only once to a brand-new, dedicated FPI Supabase project.
-- ============================================================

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



-- ============================================================
-- SOURCE MIGRATION: supabase/migrations/20261130153000_halftime_archive_source_fixture.sql
-- Apply only once to a brand-new, dedicated FPI Supabase project.
-- ============================================================

alter table public.halftime_prediction_archive add column if not exists source_fixture_id text;
create index if not exists halftime_archive_source_fixture_idx on public.halftime_prediction_archive(source_fixture_id) where result_verified=false and source_fixture_id is not null;


-- ============================================================
-- SOURCE MIGRATION: supabase/migrations/20261130160000_halftime_archive_validation_timestamps.sql
-- Apply only once to a brand-new, dedicated FPI Supabase project.
-- ============================================================

-- Complète l'archive HT pour permettre une validation chronologique sans
-- inventer l'heure exacte du coup de sifflet final.
alter table public.halftime_prediction_archive
  add column if not exists kickoff_at timestamptz,
  add column if not exists predicted_at timestamptz,
  add column if not exists prediction_type text not null default 'half_time',
  add column if not exists status text not null default 'pending',
  add column if not exists prediction_archived_before_final boolean not null default true,
  add column if not exists result_checked_at timestamptz;

update public.halftime_prediction_archive
set predicted_at = coalesce(predicted_at, archived_at, observed_at),
    status = case when result_verified then 'finished' else 'pending' end,
    result_checked_at = coalesce(result_checked_at, verified_at)
where predicted_at is null or status is null or result_checked_at is null;

create index if not exists halftime_archive_pending_result_idx
  on public.halftime_prediction_archive(status, result_verified, observed_at);



-- ============================================================
-- SOURCE MIGRATION: supabase/migrations/20261130170000_provider_daily_request_usage.sql
-- Apply only once to a brand-new, dedicated FPI Supabase project.
-- ============================================================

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

-- ============================================================
-- SOURCE MIGRATION: supabase/migrations/20261201100000_learning_gate_count_halftime_archive.sql
-- Also run this migration on an existing FPI database before enabling learning.
-- ============================================================

-- Le collecteur HT stocke ses résultats vérifiés dans l'archive dédiée.
-- Le verrou doit reconnaître cette source sans additionner potentiellement
-- deux fois les mêmes matchs présents aussi dans match_results.
create or replace function public.fpi_guard_learning_gate()
returns trigger
language plpgsql
security definer
set search_path = ''
as $$
declare
  verified_match_results integer;
  verified_halftime_archives integer;
  verified_count integer;
  evaluation_passed boolean;
  evaluation_sample_size integer;
begin
  if new.learning_enabled is true then
    select count(*) into verified_match_results
    from public.match_results
    where verified is true;

    select count(*) into verified_halftime_archives
    from public.halftime_prediction_archive
    where result_verified is true and status = 'finished';

    -- Approche volontairement conservatrice : ne pas additionner deux tables
    -- qui pourraient contenir le même match sous deux identifiants différents.
    verified_count := greatest(verified_match_results, verified_halftime_archives);

    if verified_count < 100 then
      raise exception 'FPI learning gate: at least 100 verified completed matches required; found % (match_results %, halftime_archive %)',
        verified_count, verified_match_results, verified_halftime_archives;
    end if;

    if new.approved_evaluation_id is null then
      raise exception 'FPI learning gate: an approved evaluation is required';
    end if;

    select passed, sample_size
      into evaluation_passed, evaluation_sample_size
    from public.model_evaluations
    where id = new.approved_evaluation_id;

    if coalesce(evaluation_passed, false) is not true
       or coalesce(evaluation_sample_size, 0) < 100 then
      raise exception 'FPI learning gate: approved evaluation must pass with sample size >= 100';
    end if;

    if new.enabled_at is null then
      new.enabled_at := now();
    end if;
  else
    new.enabled_at := null;
  end if;

  new.updated_at := now();
  return new;
end;
$$;

revoke all on function public.fpi_guard_learning_gate() from public, anon, authenticated;
grant execute on function public.fpi_guard_learning_gate() to service_role;



-- ============================================================
-- SOURCE MIGRATION: supabase/migrations/20261201170000_universal_prediction_archive.sql
-- ============================================================

-- Archive universelle de chaque prediction FPI (pre-match et live).
-- Une ligne = une version de prediction; prediction_key rend les retries idempotents.
create table if not exists public.prediction_archive (
  id uuid primary key default gen_random_uuid(),
  prediction_key text not null unique,
  canonical_match_key text not null,
  provider_code text not null,
  source_fixture_id text,
  prediction_type text not null check (prediction_type in ('pre_match','half_time','live','other')),
  competition_name text,
  season_label text,
  kickoff_at timestamptz,
  home_team text not null,
  away_team text not null,
  observed_at timestamptz not null,
  predicted_at timestamptz not null,
  model_id text,
  model_version text,
  evaluation_id text,
  model_validation_status text,
  evaluation_sample_size integer,
  predicted_outcome text,
  probability_home numeric(9,8) check (probability_home is null or probability_home between 0 and 1),
  probability_draw numeric(9,8) check (probability_draw is null or probability_draw between 0 and 1),
  probability_away numeric(9,8) check (probability_away is null or probability_away between 0 and 1),
  input_snapshot jsonb not null default '{}'::jsonb,
  prediction_snapshot jsonb not null default '{}'::jsonb,
  result_status text,
  final_home_score integer check (final_home_score is null or final_home_score >= 0),
  final_away_score integer check (final_away_score is null or final_away_score >= 0),
  result_verified boolean not null default false,
  result_source text,
  result_checked_at timestamptz,
  created_at timestamptz not null default now(),
  check (probability_home is null or probability_draw is null or probability_away is null
         or abs(probability_home + probability_draw + probability_away - 1) <= 0.02)
);
create index if not exists prediction_archive_match_idx
  on public.prediction_archive(canonical_match_key, predicted_at desc);
create index if not exists prediction_archive_pending_result_idx
  on public.prediction_archive(result_verified, kickoff_at)
  where result_verified = false and source_fixture_id is not null;
create index if not exists prediction_archive_learning_idx
  on public.prediction_archive(prediction_type, result_verified, predicted_at);
alter table public.prediction_archive enable row level security;
revoke all on table public.prediction_archive from anon, authenticated;
grant all on table public.prediction_archive to service_role;

-- Dataset directement exploitable: uniquement predictions avec résultat vérifié.
create or replace view public.prediction_learning_dataset as
select id, prediction_key, canonical_match_key, provider_code, source_fixture_id,
       prediction_type, competition_name, season_label, kickoff_at,
       home_team, away_team, observed_at, predicted_at, model_id, model_version,
       evaluation_id, model_validation_status, evaluation_sample_size,
       predicted_outcome, probability_home, probability_draw, probability_away,
       input_snapshot, prediction_snapshot, result_status,
       final_home_score, final_away_score, result_source, result_checked_at
from public.prediction_archive
where result_verified = true
  and final_home_score is not null and final_away_score is not null;

-- La vue ne doit pas contourner la politique de confidentialité via PostgREST.
revoke all on table public.prediction_learning_dataset from anon, authenticated;
grant select on table public.prediction_learning_dataset to service_role;




-- ============================================================
-- SOURCE MIGRATION: supabase/migrations/20261201180000_auto_archive_predictions_and_results.sql
-- Apply only once to a brand-new, dedicated FPI Supabase project.
-- ============================================================

-- Capture automatiquement toutes les lignes public.predictions.
-- Les résultats vérifiés de public.match_results sont propagés par identité exacte.
-- Aucun rapprochement par noms d'équipes seuls.

create or replace function public.fpi_archive_prediction_row()
returns trigger
language plpgsql
security definer
set search_path = ''
as $$
declare
  m record;
  source_code text;
  canonical_key text;
begin
  select
    mt.id as match_id,
    mt.external_id,
    mt.kickoff_at,
    mt.season_label,
    mt.source_id,
    ht.name as home_team,
    at.name as away_team,
    cp.name as competition_name,
    ds.code as provider_code
  into m
  from public.matches mt
  join public.teams ht on ht.id = mt.home_team_id
  join public.teams at on at.id = mt.away_team_id
  left join public.competitions cp on cp.id = mt.competition_id
  left join public.data_sources ds on ds.id = mt.source_id
  where mt.id = new.match_id;

  if not found then
    raise exception 'FPI archive: match % not found for prediction %', new.match_id, new.id;
  end if;

  source_code := coalesce(m.provider_code, 'fpi-internal');
  canonical_key := source_code || ':' ||
    coalesce(m.external_id, 'internal:' || m.match_id::text);

  insert into public.prediction_archive (
    prediction_key, canonical_match_key, provider_code, source_fixture_id,
    prediction_type, competition_name, season_label, kickoff_at,
    home_team, away_team, observed_at, predicted_at,
    model_id, model_version, predicted_outcome,
    probability_home, probability_draw, probability_away,
    input_snapshot, prediction_snapshot
  )
  values (
    'fpi-predictions-table:' || new.id::text,
    canonical_key, source_code, m.external_id,
    new.prediction_type, m.competition_name, m.season_label, m.kickoff_at,
    m.home_team, m.away_team, new.generated_at, new.generated_at,
    new.model_name, new.model_version, new.predicted_outcome,
    new.probability_home, new.probability_draw, new.probability_away,
    coalesce(new.input_snapshot, '{}'::jsonb), to_jsonb(new)
  )
  on conflict (prediction_key) do nothing;

  return new;
end;
$$;

drop trigger if exists fpi_archive_prediction_after_insert on public.predictions;
create trigger fpi_archive_prediction_after_insert
after insert on public.predictions
for each row execute function public.fpi_archive_prediction_row();

create or replace function public.fpi_propagate_verified_result()
returns trigger
language plpgsql
security definer
set search_path = ''
as $$
declare
  m record;
  source_code text;
  canonical_key text;
begin
  if new.verified is not true then
    return new;
  end if;

  select mt.id as match_id, mt.external_id, mt.source_id,
         ds.code as provider_code
    into m
  from public.matches mt
  left join public.data_sources ds on ds.id = mt.source_id
  where mt.id = new.match_id;

  if not found then
    raise exception 'FPI result archive: match % not found', new.match_id;
  end if;

  source_code := coalesce(m.provider_code, 'fpi-internal');
  canonical_key := source_code || ':' ||
    coalesce(m.external_id, 'internal:' || m.match_id::text);

  -- Si un identifiant fournisseur existe, on utilise le couple exact
  -- fournisseur + fixture. Sinon, on reste strictement sur l'ID interne FPI.
  if m.external_id is not null then
    update public.prediction_archive
       set final_home_score = new.home_score,
           final_away_score = new.away_score,
           result_status = 'finished',
           result_verified = true,
           result_source = source_code,
           result_checked_at = coalesce(new.verified_at, now())
     where provider_code = source_code
       and source_fixture_id = m.external_id
       and result_verified = false;
  else
    update public.prediction_archive
       set final_home_score = new.home_score,
           final_away_score = new.away_score,
           result_status = 'finished',
           result_verified = true,
           result_source = source_code,
           result_checked_at = coalesce(new.verified_at, now())
     where canonical_match_key = canonical_key
       and result_verified = false;
  end if;

  return new;
end;
$$;

drop trigger if exists fpi_propagate_verified_result_after_write on public.match_results;
create trigger fpi_propagate_verified_result_after_write
after insert or update of verified, home_score, away_score
on public.match_results
for each row
when (new.verified is true)
execute function public.fpi_propagate_verified_result();

alter table public.prediction_archive enable row level security;
revoke all on table public.prediction_archive from anon, authenticated;
grant all on table public.prediction_archive to service_role;
revoke all on function public.fpi_archive_prediction_row() from public, anon, authenticated;
revoke all on function public.fpi_propagate_verified_result() from public, anon, authenticated;
grant execute on function public.fpi_archive_prediction_row() to service_role;
grant execute on function public.fpi_propagate_verified_result() to service_role;


-- Backfill idempotent: récupérer aussi les prédictions déjà présentes avant
-- l'installation du trigger (la clé stable est l'ID de la ligne predictions).
insert into public.prediction_archive (
  prediction_key, canonical_match_key, provider_code, source_fixture_id,
  prediction_type, competition_name, season_label, kickoff_at,
  home_team, away_team, observed_at, predicted_at,
  model_id, model_version, predicted_outcome,
  probability_home, probability_draw, probability_away,
  input_snapshot, prediction_snapshot
)
select
  'fpi-predictions-table:' || p.id::text,
  coalesce(ds.code, 'fpi-internal') || ':' ||
    coalesce(m.external_id, 'internal:' || m.id::text),
  coalesce(ds.code, 'fpi-internal'), m.external_id,
  p.prediction_type, cp.name, m.season_label, m.kickoff_at,
  ht.name, at.name, p.generated_at, p.generated_at,
  p.model_name, p.model_version, p.predicted_outcome,
  p.probability_home, p.probability_draw, p.probability_away,
  coalesce(p.input_snapshot, '{}'::jsonb), to_jsonb(p)
from public.predictions p
join public.matches m on m.id = p.match_id
join public.teams ht on ht.id = m.home_team_id
join public.teams at on at.id = m.away_team_id
left join public.competitions cp on cp.id = m.competition_id
left join public.data_sources ds on ds.id = m.source_id
on conflict (prediction_key) do nothing;

-- Backfill des résultats déjà vérifiés, en gardant le même rapprochement strict.
update public.prediction_archive pa
   set final_home_score = r.home_score,
       final_away_score = r.away_score,
       result_status = 'finished',
       result_verified = true,
       result_source = coalesce(ds.code, 'fpi-internal'),
       result_checked_at = coalesce(r.verified_at, r.fetched_at, now())
from public.match_results r
join public.matches m on m.id = r.match_id
left join public.data_sources ds on ds.id = m.source_id
where r.verified is true
  and (
    (m.external_id is not null
      and pa.provider_code = coalesce(ds.code, 'fpi-internal')
      and pa.source_fixture_id = m.external_id)
    or
    (m.external_id is null
      and pa.canonical_match_key = coalesce(ds.code, 'fpi-internal')
        || ':internal:' || m.id::text)
  )
  and pa.result_verified = false;
