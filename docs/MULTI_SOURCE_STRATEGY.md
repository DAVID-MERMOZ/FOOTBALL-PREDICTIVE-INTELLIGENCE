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


## Compositions et identité des joueurs

L'adaptateur API-Football normalise désormais les compositions en séparant explicitement
les titulaires (`role=starter`) et les remplaçants (`role=substitute`). Chaque joueur
conserve son identifiant propre au fournisseur, son nom, son numéro, son poste et sa
position de grille lorsqu'ils sont fournis.

Une composition n'est rapprochée d'un match multi-fournisseur que si l'appel transmet
`match_canonical_id`, déjà résolu à partir de l'identité canonique du match. Sans cette
clé, la composition reste exploitable isolément mais n'est pas fusionnée avec une autre
source. Les identifiants numériques de joueurs et de clubs restent propres à leur API :
aucune fusion inter-fournisseurs n'est faite sur ces seuls nombres. Les homonymes ne sont
donc pas supposés être la même personne.

Exemple d'appel conceptuel : demander les compositions avec l'identifiant de match
canonique précédemment établi. Ne pas transmettre un identifiant API-Football comme
s'il s'agissait d'un identifiant universel.


## Absences, événements et statistiques par rencontre

L'adaptateur API-Football conserve désormais, pour les absences, le type, le motif,
la date, l'équipe, le joueur et les identifiants propres à l'API. La clé joueur est
explicitement préfixée par le fournisseur. Elle ne permet donc pas de fusionner
automatiquement le même joueur entre deux fournisseurs. Une absence ne reçoit une
identité de rencontre canonique que si le match a été préalablement rapproché et que
`match_canonical_id` est fourni.

Les événements conservent la minute, le temps additionnel, l'équipe, le joueur, le type
et le détail. Les statistiques sont structurées par équipe et ne sont rapprochées
entre sources que lorsqu'une identité canonique de match est fournie. Les données
manquantes restent manquantes : aucune absence, statistique ou identité de joueur
n'est déduite par défaut.
