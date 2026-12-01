-- Migration 10: rotation équitable des matchs en attente de résultat.
-- Un match encore en cours ou un incident fournisseur ne doit pas bloquer
-- les autres matchs dans la limite de cinq vérifications par cycle.
alter table public.halftime_prediction_archive
  add column if not exists last_result_check_at timestamptz,
  add column if not exists result_check_attempts integer not null default 0;

create index if not exists halftime_archive_pending_result_rotation_idx
  on public.halftime_prediction_archive
  (last_result_check_at nulls first, observed_at)
  where result_verified = false and source_fixture_id is not null;
