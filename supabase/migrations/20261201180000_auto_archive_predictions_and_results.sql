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
where true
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
