# Validation des prédictions à la mi-temps

Cette validation est séparée du pré-match : une prédiction à la mi-temps est
produite après le coup d'envoi. Chaque archive doit donc comporter
`kickoff_at`, `observed_at`, `predicted_at`, `finished_at`, le type
`half_time`, un statut final, un résultat vérifié et l'indicateur
`prediction_archived_before_final=true`.

Règles :
- `kickoff_at <= observed_at <= predicted_at < finished_at`.
- Une seule archive évaluée par match ; les archives non vérifiées ou tardives
  sont exclues.
- Séparation chronologique : anciens matchs pour développement, matchs les plus
  récents pour holdout ; aucun mélange aléatoire.
- Métriques : Brier multiclasses, log loss et accuracy 1X2.
- Les 100 matchs vérifiés sont un minimum de constitution du jeu de données,
  pas une preuve de qualité. Le holdout indépendant et l'approbation humaine
  restent obligatoires avant activation.
- Cette étape n'entraîne aucun modèle et ne fabrique aucune probabilité.
