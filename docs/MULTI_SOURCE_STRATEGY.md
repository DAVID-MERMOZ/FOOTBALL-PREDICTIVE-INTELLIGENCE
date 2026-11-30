# FPI — Stratégie multi-fournisseurs sans abonnement

## Sources et rôle
- **API-Football** : adaptateur initial pour fixtures, résultats, compositions, remplaçants, blessures/indisponibilités, événements et statistiques. Les données varient selon la couverture de chaque compétition; vérifier `leagues.coverage` avant de compter sur une donnée.
- **football-data.org** : adaptateur initial pour calendrier et résultats dans les compétitions autorisées par le plan. Il ne remplace pas une source de compositions ou blessures.
- **StatsBomb Open Data** : accès à des archives historiques ciblées pour événements et compositions, pas un flux live ni une couverture universelle.
- **Sportmonks** : source complémentaire candidate. Pas encore d'adaptateur FPI; son offre gratuite et la couverture des compétitions doivent être confirmées dans son Coverage Finder avant développement.

## Normalisation commune
Les fournisseurs API-Football et football-data.org sont convertis vers des champs communs pour les rencontres : `canonical_id`, `source_id`, équipes, date UTC, compétition, statut et score. Les identifiants numériques des fournisseurs restent des `source_id` et ne sont jamais considérés comme équivalents entre API.

La clé de rencontre canonique actuelle est formée des noms normalisés des deux équipes et de l'heure UTC à la minute. Elle ne rapproche pas les rencontres si les noms ou horaires divergent; ces cas doivent rester séparés jusqu'à validation d'un mapping explicite.

Compositions, absences, événements et statistiques gardent leur structure métier et leur identifiant de source. Leur rattachement à une rencontre exige un mapping vérifié du match; pas de rapprochement par simple identifiant numérique fournisseur.

## Agrégation et qualité
- Interroge les fournisseurs configurés en parallèle et isole les erreurs/timeouts.
- Conserve la provenance par observation.
- Signale les désaccords champ par champ et ne choisit pas arbitrairement une valeur conflictuelle.
- L'indice de qualité est un indicateur technique de corroboration, pas une probabilité que l'information soit vraie ni une mesure de performance prédictive.
- Les sources qui republient le même fournisseur sous-jacent ne sont pas indépendantes.

## Limites et activation
Les adaptateurs ne sont pas encore un service de collecte actif. Les clés API doivent être obtenues gratuitement par l'utilisateur, configurées dans des secrets d'environnement et jamais commitées. Le stockage brut permanent et le déploiement Supabase FPI restent à connecter. Aucune donnée réelle n'a encore été collectée ni évaluée.

Les quotas, tarifs et couvertures changent : vérifier les pages officielles avant activation. API-Football documente les endpoints fixtures, lineups, injuries, events et statistics; la disponibilité réelle varie par compétition et saison.
