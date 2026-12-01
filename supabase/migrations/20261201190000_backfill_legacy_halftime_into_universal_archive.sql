-- Backfill idempotent des anciennes archives mi-temps vers l'archive universelle.
-- Les données historiques restent dans halftime_prediction_archive.
-- Aucune identité de match n'est construite à partir des seuls noms d'équipes.

insert into public.prediction_archive (
  prediction_key,
  canonical_match_key,
  provider_code,
  source_fixture_id,
  prediction_type,
  kickoff_at,
  home_team,
  away_team,
  observed_at,
  predicted_at,
  model_id,
  model_version,
  predicted_outcome,
  probability_home,
  probability_draw,
  probability_away,
  input_snapshot,
  prediction_snapshot,
  result_status,
  final_home_score,
  final_away_score,
  result_verified,
  result_source,
  result_checked_at
)
select
  'fpi-halftime-legacy:' || h.match_key,
  case
    when h.source_fixture_id is not null
      then 'api-football:' || h.source_fixture_id
    else 'fpi-halftime-legacy:' || h.match_key
  end,
  case when h.source_fixture_id is not null then 'api-football' else 'fpi-halftime-legacy' end,
  h.source_fixture_id,
  'half_time',
  h.kickoff_at,
  coalesce(h.home_team, 'Équipe domicile inconnue'),
  coalesce(h.away_team, 'Équipe extérieure inconnue'),
  h.observed_at,
  coalesce(h.predicted_at, h.archived_at, h.observed_at),
  coalesce(h.analysis_snapshot ->> 'model_id', h.analysis_snapshot ->> 'model_name'),
  coalesce(h.analysis_snapshot ->> 'model_version', h.analysis_snapshot ->> 'version'),
  coalesce(h.analysis_snapshot ->> 'predicted_outcome', h.analysis_snapshot ->> 'outcome'),
  case
    when (h.analysis_snapshot #>> '{probabilities,home}') ~ '^(0(\\.[0-9]+)?|1(\\.0+)?)$'
      then (h.analysis_snapshot #>> '{probabilities,home}')::numeric
    when (h.analysis_snapshot ->> 'probability_home') ~ '^(0(\\.[0-9]+)?|1(\\.0+)?)$'
      then (h.analysis_snapshot ->> 'probability_home')::numeric
    else null
  end,
  case
    when (h.analysis_snapshot #>> '{probabilities,draw}') ~ '^(0(\\.[0-9]+)?|1(\\.0+)?)$'
      then (h.analysis_snapshot #>> '{probabilities,draw}')::numeric
    when (h.analysis_snapshot ->> 'probability_draw') ~ '^(0(\\.[0-9]+)?|1(\\.0+)?)$'
      then (h.analysis_snapshot ->> 'probability_draw')::numeric
    else null
  end,
  case
    when (h.analysis_snapshot #>> '{probabilities,away}') ~ '^(0(\\.[0-9]+)?|1(\\.0+)?)$'
      then (h.analysis_snapshot #>> '{probabilities,away}')::numeric
    when (h.analysis_snapshot ->> 'probability_away') ~ '^(0(\\.[0-9]+)?|1(\\.0+)?)$'
      then (h.analysis_snapshot ->> 'probability_away')::numeric
    else null
  end,
  coalesce(h.context_snapshot, '{}'::jsonb) ||
    jsonb_build_object(
      'legacy_archive_table', 'halftime_prediction_archive',
      'legacy_match_key', h.match_key,
      'halftime_home_score', h.halftime_home_score,
      'halftime_away_score', h.halftime_away_score
    ),
  coalesce(h.analysis_snapshot, '{}'::jsonb) ||
    jsonb_build_object(
      'legacy_archive_table', 'halftime_prediction_archive',
      'legacy_match_key', h.match_key,
      'prediction_archived_before_final', h.prediction_archived_before_final
    ),
  case when h.result_verified and h.final_home_score is not null and h.final_away_score is not null
       then 'finished' else coalesce(h.status, 'pending') end,
  case when h.result_verified then h.final_home_score else null end,
  case when h.result_verified then h.final_away_score else null end,
  (h.result_verified and h.final_home_score is not null and h.final_away_score is not null),
  case when h.result_verified then coalesce(h.verification_source, 'legacy-halftime-archive') else null end,
  case when h.result_verified then coalesce(h.result_checked_at, h.verified_at) else null end
from public.halftime_prediction_archive h
where h.match_key is not null
on conflict (prediction_key) do nothing;

-- Les résultats vérifiés ultérieurement dans l'archive HT sont répercutés
-- uniquement par l'identifiant exact du fournisseur lorsqu'il existe.
create or replace function public.fpi_sync_legacy_halftime_result()
returns trigger
language plpgsql
security definer
set search_path = ''
as $$
begin
  if new.result_verified is true
     and new.final_home_score is not null
     and new.final_away_score is not null then
    update public.prediction_archive
       set final_home_score = new.final_home_score,
           final_away_score = new.final_away_score,
           result_status = 'finished',
           result_verified = true,
           result_source = coalesce(new.verification_source, 'legacy-halftime-archive'),
           result_checked_at = coalesce(new.result_checked_at, new.verified_at, now())
     where prediction_key = 'fpi-halftime-legacy:' || new.match_key
       and result_verified = false;
  end if;
  return new;
end;
$$;

drop trigger if exists fpi_sync_legacy_halftime_result_after_write
  on public.halftime_prediction_archive;
create trigger fpi_sync_legacy_halftime_result_after_write
after insert or update of result_verified, final_home_score, final_away_score
on public.halftime_prediction_archive
for each row
when (new.result_verified is true)
execute function public.fpi_sync_legacy_halftime_result();

revoke all on function public.fpi_sync_legacy_halftime_result() from public, anon, authenticated;
grant execute on function public.fpi_sync_legacy_halftime_result() to service_role;
