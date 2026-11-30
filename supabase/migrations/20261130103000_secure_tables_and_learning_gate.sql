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
