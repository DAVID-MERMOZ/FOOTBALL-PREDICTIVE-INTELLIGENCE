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
