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
