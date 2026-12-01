"""Tableau de bord FPI en lecture seule."""
from __future__ import annotations

import os

import streamlit as st

st.set_page_config(page_title="FPI — Football Predictive Intelligence", page_icon="⚽", layout="wide")
st.title("⚽ FPI — Football Predictive Intelligence")
st.caption("Suivi des collectes, archives mi-temps, résultats vérifiés et état du modèle.")

database_url = os.getenv("DATABASE_URL", "")
if not database_url:
    try:
        database_url = st.secrets.get("DATABASE_URL", "")
    except Exception:
        database_url = ""

if not database_url:
    st.warning(
        "Connexion Supabase non configurée dans cet environnement. "
        "Ajoutez DATABASE_URL dans les secrets de l'hébergement Streamlit. "
        "Ne collez jamais cette valeur dans le chat ni dans le dépôt GitHub."
    )
    st.subheader("Modules FPI")
    st.markdown(
        "- **Pré-match** : historique vérifié, forme, compositions, absences, banc et tactiques.\n"
        "- **Mi-temps** : détection HT, archivage du score et du contexte, vérification du résultat final.\n"
        "- **Notifications** : envoi Telegram uniquement avec un modèle explicitement validé.\n"
        "- **Évaluation** : séparation chronologique, Brier Score, Log Loss et contrôle du seuil de 100 matchs."
    )
    st.info(
        "État actuel connu : la collecte HT et l'archivage sont installés. "
        "Aucun modèle probabiliste FPI n'est encore déclaré validé ; "
        "les alertes sans pronostic restent bloquées."
    )
    st.stop()

try:
    import psycopg
    from psycopg.rows import dict_row

    with psycopg.connect(database_url, connect_timeout=8, row_factory=dict_row) as conn:
        counts = conn.execute(
            """
            select
              (select count(*) from public.matches) as matches,
              (select count(*) from public.predictions) as predictions,
              (select count(*) from public.halftime_prediction_archive) as halftime_archives,
              (select count(*) from public.halftime_prediction_archive where result_verified) as verified_halftime,
              (select count(*) from public.match_results where verified) as verified_results
            """
        ).fetchone()
        gate = conn.execute(
            "select learning_enabled, required_verified_matches, enabled_at "
            "from public.learning_gate where id=1"
        ).fetchone()
        latest = conn.execute(
            """
            select observed_at, home_team, away_team, halftime_home_score,
                   halftime_away_score, result_verified, analysis_snapshot
            from public.halftime_prediction_archive
            order by observed_at desc limit 10
            """
        ).fetchall()
        recent_predictions = conn.execute(
            """
            select prediction_type, model_name, model_version, generated_at,
                   probability_home, probability_draw, probability_away,
                   predicted_outcome, is_published
            from public.predictions
            order by generated_at desc limit 10
            """
        ).fetchall()

    st.success("Connexion à la base FPI réussie.")
    cols = st.columns(5)
    labels = [
        ("Matchs", counts["matches"]),
        ("Prédictions", counts["predictions"]),
        ("Archives HT", counts["halftime_archives"]),
        ("HT vérifiées", counts["verified_halftime"]),
        ("Résultats vérifiés", counts["verified_results"]),
    ]
    for col, (label, value) in zip(cols, labels):
        col.metric(label, value)

    st.subheader("Verrou d'apprentissage")
    if gate:
        if gate["learning_enabled"]:
            st.success("Apprentissage activé après validation et approbation.")
        else:
            st.warning(
                f"Apprentissage désactivé — seuil requis : "
                f"{gate['required_verified_matches']} matchs terminés et vérifiés."
            )
    else:
        st.error("Ligne learning_gate absente : vérifier les migrations SQL.")

    st.subheader("Dernières observations à la mi-temps")
    if latest:
        st.dataframe(
            [
                {
                    "Observé le (UTC)": row["observed_at"],
                    "Match": f'{row["home_team"] or "?"} — {row["away_team"] or "?"}',
                    "Score HT": f'{row["halftime_home_score"]}–{row["halftime_away_score"]}',
                    "Résultat vérifié": row["result_verified"],
                    "Statut analyse": (row["analysis_snapshot"] or {}).get("status", "non renseigné"),
                }
                for row in latest
            ],
            use_container_width=True,
            hide_index=True,
        )
    else:
        st.info("Aucune archive mi-temps enregistrée pour le moment.")

    st.subheader("Dernières prédictions enregistrées")
    if recent_predictions:
        st.dataframe(recent_predictions, use_container_width=True, hide_index=True)
    else:
        st.info("Aucune prédiction probabiliste enregistrée.")

    st.subheader("Archive universelle des prédictions — export apprentissage")
    verified_only = st.checkbox("Exporter uniquement les prédictions avec résultat vérifié", value=True)
    try:
        with psycopg.connect(database_url, connect_timeout=8, row_factory=dict_row) as conn:
            archive_table = "prediction_learning_dataset" if verified_only else "prediction_archive"
            archive_rows = conn.execute(
                f"select * from public.{archive_table} order by predicted_at asc limit 100000"
            ).fetchall()
        if archive_rows:
            import pandas as pd
            export_df = pd.DataFrame([dict(row) for row in archive_rows])
            for column in export_df.columns:
                if export_df[column].map(lambda value: isinstance(value, (dict, list))).any():
                    export_df[column] = export_df[column].map(
                        lambda value: __import__("json").dumps(value, ensure_ascii=False, default=str)
                        if isinstance(value, (dict, list)) else value
                    )
            st.metric("Lignes exportables", len(export_df))
            st.download_button(
                "Télécharger le fichier CSV pour l'apprentissage",
                data=export_df.to_csv(index=False).encode("utf-8-sig"),
                file_name="fpi_predictions_verified.csv" if verified_only else "fpi_predictions_all.csv",
                mime="text/csv",
            )
            st.dataframe(export_df.tail(20), use_container_width=True, hide_index=True)
        else:
            st.info("Aucune ligne dans cette vue pour le moment.")
    except Exception as archive_error:
        st.error(f"Archive universelle indisponible : {type(archive_error).__name__}: {archive_error}")
        st.caption("Appliquer la migration 20261201170000_universal_prediction_archive.sql dans Supabase.")

    st.caption(
        "Tableau en lecture seule. Les statistiques descriptives ne constituent pas "
        "une preuve de performance prédictive. Les secrets restent côté serveur."
    )
except Exception as exc:
    st.error(f"Connexion ou lecture de la base impossible : {type(exc).__name__}: {exc}")
    st.caption(
        "Vérifiez DATABASE_URL, les migrations FPI et l'accès réseau PostgreSQL. "
        "Aucune donnée n'a été modifiée."
    )
