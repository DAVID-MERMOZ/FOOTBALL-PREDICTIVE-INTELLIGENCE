from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_learning_gate_is_not_enabled_by_default():
    schema = (ROOT / "supabase/migrations/001_initial_schema.sql").read_text()
    security = (
        ROOT
        / "supabase/migrations/20261130103000_secure_tables_and_learning_gate.sql"
    ).read_text()
    assert "learning_enabled boolean not null default false" in schema
    assert "at least 100" in security
    assert "approved_evaluation_id" in security
    assert "evaluation_sample_size" in security


def test_all_initial_tables_have_rls_lockdown_migration():
    security = (
        ROOT
        / "supabase/migrations/20261130103000_secure_tables_and_learning_gate.sql"
    ).read_text()
    tables = [
        "data_sources", "competitions", "teams", "players", "matches",
        "ingestion_runs", "raw_payloads", "lineup_snapshots", "match_lineups",
        "player_availability", "team_tactical_snapshots", "match_statistics",
        "match_events", "odds_snapshots", "predictions", "match_results",
        "model_evaluations", "learning_gate",
    ]
    assert "enable row level security" in security
    assert "revoke all on table" in security
    for table in tables:
        assert f"'{table}'" in security
