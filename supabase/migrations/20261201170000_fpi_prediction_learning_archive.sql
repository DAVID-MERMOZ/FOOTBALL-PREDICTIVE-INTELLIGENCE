-- Migration 11: archive append-only des prédictions et dataset d'apprentissage exportable.
-- Une ligne par rencontre, phase et version de modèle. Les prédictions brutes restent
-- séparées de l'archive HT historique utilisée par le vérificateur des résultats.
create table if not exists public.fpi_prediction_archive (
  id uuid primary key default gen_random_uuid(),
  prediction_key text not null unique,
  match_key text not null,
  source_provider text not null default 'api-football',
  source_fixture_id text,
  prediction_type text not null,
  observed_at timestamptz not null,
  predicted_at timestamptz not null,
  home_team text,
  away_team text,
  home_score integer check (home_score is null or home_score >= 0),
  away_score integer check (away_score is null or away_score >= 0),
  prediction_status text not null,
  predicted_outcome text,
  probabilities jsonb,
  model_id text,
  model_version text,
  evaluation_id text,
  model_validation_status text,
  model_evaluation_sample_size integer,
  context_snapshot jsonb not null default '{}'::jsonb,
  analysis_snapshot jsonb not null default '{}'::jsonb,
  created_at timestamptz not null default now(),
  constraint fpi_prediction_probabilities_object
    check (probabilities is null or jsonb_typeof(probabilities) = 'object')
);

create index if not exists fpi_prediction_archive_match_idx
  on public.fpi_prediction_archive(match_key, observed_at);
create index if not exists fpi_prediction_archive_training_idx
  on public.fpi_prediction_archive(prediction_type, prediction_status, observed_at);

alter table public.fpi_prediction_archive enable row level security;
revoke all on table public.fpi_prediction_archive from anon, authenticated;
grant all on table public.fpi_prediction_archive to service_role;

-- Vue unique pour récupérer prédictions + score final vérifié sans rapprochement manuel.
create or replace view public.fpi_learning_dataset as
select
  p.id as prediction_id,
  p.prediction_key,
  p.match_key,
  p.source_provider,
  p.source_fixture_id,
  p.prediction_type,
  p.observed_at,
  p.predicted_at,
  p.home_team,
  p.away_team,
  p.home_score as halftime_home_score,
  p.away_score as halftime_away_score,
  p.prediction_status,
  p.predicted_outcome,
  p.probabilities,
  p.model_id,
  p.model_version,
  p.evaluation_id,
  p.model_validation_status,
  p.model_evaluation_sample_size,
  p.context_snapshot,
  p.analysis_snapshot,
  a.final_home_score,
  a.final_away_score,
  a.result_verified,
  a.verification_source,
  a.result_checked_at,
  case
    when a.result_verified is true and a.final_home_score > a.final_away_score then 'home'
    when a.result_verified is true and a.final_home_score = a.final_away_score then 'draw'
    when a.result_verified is true and a.final_home_score < a.final_away_score then 'away'
    else null
  end as actual_outcome
from public.fpi_prediction_archive p
left join public.halftime_prediction_archive a
  on a.match_key = p.match_key;

grant select on public.fpi_learning_dataset to service_role;

comment on table public.fpi_prediction_archive is
  'Archive append-only des prédictions FPI; une clé déterministe évite les doublons.';
comment on view public.fpi_learning_dataset is
  'Dataset exportable: prédictions et résultats finaux vérifiés rapprochés par match_key canonique.';
