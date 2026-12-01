# Archive universelle des prédictions FPI

## Objectif
Chaque prédiction effectivement produite doit être conservée indépendamment de Telegram.
Une ligne de `public.prediction_archive` représente une version de prédiction; les
révisions d'un même match restent donc historisées. La clé `prediction_key` rend
les répétitions du même événement idempotentes. L'identité de rapprochement est
le fournisseur + l'identifiant exact du match, jamais les seuls noms des équipes.

## Déploiement
1. Dans le SQL Editor du projet Supabase FPI, exécuter une seule fois
   `supabase/migrations/20261201170000_universal_prediction_archive.sql`.
2. Le service FPI doit être déployé depuis la branche fusionnée contenant
   `PostgresPredictionArchive`. Une prédiction HT validée n'est envoyée sur
   Telegram qu'après confirmation de son archivage; si l'écriture échoue,
   l'envoi est bloqué et le traitement peut être retenté.
3. La table archive les entrées utilisées, le contexte HT, la sortie complète,
   les probabilités, l'identité du modèle, sa version et son évaluation.

## Récupération simple
Dans le tableau de bord Streamlit, section **Archive universelle des prédictions**:
- cocher « uniquement les prédictions avec résultat vérifié » pour le dataset
  d'apprentissage prêt à analyser;
- décocher pour exporter toutes les prédictions, y compris celles en attente de résultat;
- cliquer sur le bouton CSV. Les objets JSON sont conservés sous forme de texte JSON
  dans le CSV afin de ne perdre aucun champ.

La vue SQL `public.prediction_learning_dataset` ne contient que les prédictions
associées à un score final vérifié. La table source `prediction_archive` conserve
également les prédictions sans résultat final.

## Limites et garde-fous
- Le moteur actuel du service planifié est le module mi-temps. Cette intégration
  archive ses prédictions. La table et le writer acceptent aussi `pre_match` et
  `live`; tout futur moteur pré-match doit appeler `PostgresPredictionArchive.record`
  après calcul et avant publication.
- La migration ajoute une nouvelle table; elle ne modifie ni ne supprime les archives HT
  existantes, les prédictions existantes ou les résultats.
- Le rapprochement automatique des résultats dans cette première étape reste assuré
  par l'archive HT existante. Le résultat générique de `prediction_archive` n'est pas
  rempli en rapprochant les noms d'équipes: un raccord par identifiant fournisseur
  exact et une validation des équipes/compétition/date doit être ajouté avant de
  déclarer ce dataset complet pour les prédictions pré-match.
- Le seuil d'apprentissage de 100 matchs vérifiés et l'évaluation chronologique
  restent obligatoires. L'export ne déclenche jamais l'apprentissage à lui seul.


## Migration complémentaire — capture automatique
Sur une base FPI déjà initialisée, exécuter dans Supabase SQL Editor, dans cet ordre:
1. `20261201170000_universal_prediction_archive.sql` (table et vue d'export).
2. `20261201180000_auto_archive_predictions_and_results.sql` (triggers sur
   `predictions` et `match_results`).

Ne pas réexécuter `FPI_SETUP_ALL.sql` sur une base existante. Ce fichier consolidé
contient les migrations dans l'ordre uniquement pour une installation neuve.
