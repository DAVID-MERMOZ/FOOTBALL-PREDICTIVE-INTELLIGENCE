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
