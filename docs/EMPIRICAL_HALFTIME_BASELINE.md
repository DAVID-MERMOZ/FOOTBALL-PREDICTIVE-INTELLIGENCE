# Baseline empirique mi-temps FPI — prototype expérimental

## Ce que fait le prototype

Le module `src/fpi/live/empirical_baseline.py` estime l'issue finale 1/N/2
à partir des archives de matchs observés explicitement à la mi-temps et dont
le résultat final a ensuite été vérifié par API-Football.

- Il ne consulte que les observations dont `observed_at` ET `result_checked_at`
  sont strictement antérieurs à l'instant de la nouvelle prédiction : un résultat
  qui n'était pas encore vérifié au moment de la prédiction est exclu.
- Il regroupe les cas par état du score à la pause : équipe devant / égalité /
  équipe menée, puis total de buts (0, 1, 2, 3+).
- Il utilise le groupe précis s'il contient au moins 30 cas, sinon l'ensemble
  des cas antérieurs.
- Il refuse de produire des probabilités si moins de 30 résultats antérieurs
  vérifiés sont disponibles.
- Il applique un lissage de Laplace (alpha=1) pour éviter les probabilités nulles.
- Chaque sortie est marquée `validation_status=experimental`.

## Limites importantes

Ce prototype ne prend pas encore en compte les tirs, xG, cartons, remplacements,
compositions, absences, cotes live, niveau des équipes ou compétition. Il ne
s'agit donc pas d'un modèle professionnel complet ni d'un modèle calibré.

Les notifications Telegram restent bloquées : le runner exige un modèle
explicitement `validated`, une référence d'évaluation, une version et au moins
100 observations d'évaluation. Le baseline expérimental ne satisfait pas ces
conditions.

## Validation à réaliser

1. Collecter et vérifier au moins 100 archives HT distinctes.
2. Rejouer chaque prédiction en ordre chronologique avec uniquement les
   résultats disponibles avant son observation.
3. Mesurer Brier Score, Log Loss, accuracy et calibration.
4. Comparer à des références simples et au marché lorsqu'une cote HT horodatée
   existe.
5. Réserver au moins 20 % des matchs les plus récents au holdout indépendant.
6. Ne demander une approbation humaine qu'après examen du rapport complet.

Le seuil de 100 archives n'est pas une garantie de qualité et n'active jamais
automatiquement le modèle ou les notifications.
