import pytest

from fpi.notifications.telegram import render_half_time_message


def test_message_is_created_without_secondary_data():
    message = render_half_time_message(
        {"home_team": "Home", "away_team": "Away", "home_score": 0, "away_score": 0},
        {"status": "no_validated_model", "prediction": None,
         "data_coverage": 0, "missing_optional_fields": ["statistics", "lineups"]},
    )
    assert "0 - 0" in message
    assert "non bloquantes" in message
    assert "modèle validé non disponible" in message


def test_message_escapes_team_names():
    message = render_half_time_message(
        {"home_team": "<Home>", "away_team": "Away", "home_score": 1, "away_score": 0},
        {"status": "ok", "prediction": "1", "data_coverage": 1},
    )
    assert "&lt;Home&gt;" in message


def test_missing_score_is_rejected():
    with pytest.raises(ValueError):
        render_half_time_message(
            {"home_team": "Home", "away_team": "Away"},
            {"status": "ok"},
        )
