"""Leakage-safe pre-match feature construction.

These descriptive features are not predictions or calibrated probabilities.
All evidence must be timestamped and available before the target kickoff.
"""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Iterable, Mapping


def _timestamp(value: Any) -> datetime | None:
    if isinstance(value, datetime):
        parsed = value
    elif isinstance(value, str):
        try:
            parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
        except ValueError:
            return None
    else:
        return None
    if parsed.tzinfo is None:
        return None
    return parsed.astimezone(timezone.utc)


def _before_kickoff(row: Mapping[str, Any], kickoff: datetime, field: str) -> bool:
    observed = _timestamp(row.get(field))
    return observed is not None and observed < kickoff


def _latest_per_team(
    rows: Iterable[Mapping[str, Any]], kickoff: datetime, team_key: str, time_key: str,
    *, confirmed_only: bool = False,
) -> dict[str, Mapping[str, Any]]:
    latest: dict[str, tuple[datetime, Mapping[str, Any]]] = {}
    for row in rows:
        team = row.get(team_key)
        observed = _timestamp(row.get(time_key))
        if not isinstance(team, str) or observed is None or observed >= kickoff:
            continue
        if confirmed_only and row.get("is_confirmed") is not True:
            continue
        if team not in latest or observed > latest[team][0]:
            latest[team] = (observed, row)
    return {team: item[1] for team, item in latest.items()}


def _team_form(
    team: str, kickoff: datetime, matches: Iterable[Mapping[str, Any]], limit: int,
) -> dict[str, Any]:
    eligible = []
    for match in matches:
        started = _timestamp(match.get("kickoff_at"))
        if (
            started is None or started >= kickoff or match.get("status") != "finished"
            or match.get("verified") is not True
            or match.get("home_score") is None or match.get("away_score") is None
        ):
            continue
        if team not in (match.get("home_team_id"), match.get("away_team_id")):
            continue
        eligible.append((started, match))
    eligible.sort(key=lambda item: item[0], reverse=True)
    selected = [item[1] for item in eligible[:limit]]
    if not selected:
        return {"matches": 0, "points_per_match": None, "goal_difference_per_match": None}
    points = 0
    goal_difference = 0
    for match in selected:
        home = match["home_team_id"] == team
        scored = match["home_score"] if home else match["away_score"]
        conceded = match["away_score"] if home else match["home_score"]
        goal_difference += scored - conceded
        points += 3 if scored > conceded else 1 if scored == conceded else 0
    count = len(selected)
    return {
        "matches": count,
        "points_per_match": round(points / count, 4),
        "goal_difference_per_match": round(goal_difference / count, 4),
    }


def build_pre_match_features(
    *,
    match: Mapping[str, Any],
    historical_matches: Iterable[Mapping[str, Any]],
    lineup_snapshots: Iterable[Mapping[str, Any]] = (),
    availability_records: Iterable[Mapping[str, Any]] = (),
    player_metrics: Mapping[str, Mapping[str, Any]] | None = None,
    tactical_snapshots: Iterable[Mapping[str, Any]] = (),
    form_window: int = 10,
) -> dict[str, Any]:
    """Build conservative, timestamp-bounded features for one scheduled match.

    Player metrics must be independently verified and keyed by canonical player ID.
    Missing evidence stays unknown; it is never silently converted to zero.
    """
    kickoff = _timestamp(match.get("kickoff_at"))
    home = match.get("home_team_id")
    away = match.get("away_team_id")
    if kickoff is None:
        raise ValueError("match.kickoff_at must be a timezone-aware timestamp")
    if not isinstance(home, str) or not isinstance(away, str) or home == away:
        raise ValueError("match must contain two distinct canonical team IDs")
    if form_window < 1:
        raise ValueError("form_window must be positive")

    history = list(historical_matches)
    forms = {
        team: _team_form(team, kickoff, history, form_window) for team in (home, away)
    }
    lineups = _latest_per_team(
        lineup_snapshots, kickoff, "team_id", "observed_at", confirmed_only=True
    )
    availability = _latest_per_team(
        availability_records, kickoff, "team_id", "observed_at"
    )
    tactics = _latest_per_team(
        tactical_snapshots, kickoff, "team_id", "observed_at"
    )
    metrics = player_metrics or {}
    team_details: dict[str, Any] = {}

    for team in (home, away):
        lineup = lineups.get(team)
        starters = lineup.get("starters", []) if lineup else []
        substitutes = lineup.get("substitutes", []) if lineup else []
        absence = availability.get(team)
        absent_ids = set(absence.get("unavailable_player_ids", [])) if absence else set()
        starter_impacts = []
        for player_id in absent_ids:
            if player_id not in {str(player.get("player_id")) for player in starters}:
                continue
            metric = metrics.get(player_id)
            if metric and metric.get("verified") is True and isinstance(metric.get("impact"), (int, float)):
                starter_impacts.append(float(metric["impact"]))
        bench_values = []
        for player in substitutes:
            player_id = str(player.get("player_id"))
            metric = metrics.get(player_id)
            if metric and metric.get("verified") is True and isinstance(metric.get("impact"), (int, float)):
                bench_values.append(float(metric["impact"]))
        tactic = tactics.get(team)
        team_details[team] = {
            "lineup_confirmed": lineup is not None,
            "formation": lineup.get("formation") if lineup else None,
            "starter_count": len(starters) if lineup else None,
            "substitute_count": len(substitutes) if lineup else None,
            "unavailable_starter_impact_sum": round(sum(starter_impacts), 4) if starter_impacts else None,
            "unavailable_starter_impact_coverage": len(starter_impacts),
            "bench_mean_impact": round(sum(bench_values) / len(bench_values), 4) if bench_values else None,
            "bench_metric_coverage": len(bench_values),
            "tactical_style_tags": tactic.get("style_tags") if tactic else None,
            "tactical_evidence_available": tactic is not None,
        }

    return {
        "feature_schema_version": "0.1.0",
        "match_id": match.get("canonical_id"),
        "as_of": kickoff.isoformat(),
        "home_team_id": home,
        "away_team_id": away,
        "team_form": forms,
        "team_context": team_details,
        "limitations": [
            "Features are descriptive inputs, not probabilities or a prediction.",
            "Only verified finished results strictly before kickoff enter form.",
            "Unknown or unverified player and tactical evidence remains null.",
            "Market odds are deliberately kept separate from these team features.",
        ],
    }
