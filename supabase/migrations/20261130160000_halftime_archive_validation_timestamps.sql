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
