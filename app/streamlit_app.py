import streamlit as st

st.set_page_config(page_title="FPI", page_icon="⚽", layout="wide")
st.title("FPI — Football Predictive Intelligence")
st.info("Socle initial installé. Les sources et moteurs ne sont pas encore connectés.")
st.markdown(
    "- Pré-match : compositions, absences, banc, tactique et historique.\n"
    "- Direct : état du match et statistiques à la mi-temps.\n"
    "- Historique : prédictions, résultats et vérifications.\n"
    "- Évaluation : contrôle qualité et verrou à 100 matchs vérifiés."
)
