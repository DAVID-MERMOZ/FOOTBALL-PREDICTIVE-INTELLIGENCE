# Validation du moteur prédictif FPI

## État actuel

Le dépôt contient maintenant un protocole d'évaluation chronologique dans
`src/fpi/evaluation/validation.py`. Il ne constitue pas un modèle entraîné
et ne génère aucune probabilité de match. Le module refuse d'utiliser des
archives non vérifiées, des prédictions postérieures au coup d'envoi ou des
résultats non terminés.

## Constitution du jeu de données

Chaque ligne doit fournir au minimum :

- `match_id` unique ;
- `kickoff_at` et `predicted_at` avec fuseau horaire ;
- `prediction_archived_before_kickoff=true` ;
- `status=finished` et `verified=true` ;
- score final domicile/extérieur vérifié ;
- probabilités 1/N/2 totalisant 1, archivées avant le coup d'envoi.

Les doublons, lignes non vérifiées et prédictions tardives sont exclus. La
séparation est chronologique : les matchs les plus anciens servent au train,
les plus récents au holdout. Aucun mélange aléatoire n'est utilisé.

## Mesures calculées

- Brier multiclasses (somme des erreurs quadratiques divisée par deux) ;
- log-loss ;
- exactitude du résultat 1/N/2 ;
- dix intervalles de calibration avec effectif, probabilité moyenne et
  fréquence observée.

Ces mesures décrivent le jeu évalué ; elles ne garantissent aucune performance.

## Verrou d'activation

L'activation reste fermée tant que toutes les conditions ne sont pas réunies :

1. au moins 100 matchs terminés et vérifiés ;
2. un holdout indépendant d'au moins 20 matchs ;
3. réussite documentée de l'évaluation indépendante ;
4. approbation humaine explicite.

Le seuil de 100 matchs ne déclenche pas l'entraînement automatiquement.
Aucune prédiction probabiliste ne doit être publiée par défaut tant qu'un
modèle entraîné, évalué et approuvé n'est pas effectivement raccordé.
