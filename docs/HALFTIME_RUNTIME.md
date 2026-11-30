# Exécution du module mi-temps

Le module est orchestré par `fpi.live.runner.HalfTimeRunner`. Le service
est lançable avec `python -m fpi.live.service` et utilise API-Football,
Telegram et PostgreSQL/Supabase.

## Disponibilité des données
- La panne ou l'absence d'une ressource facultative ne doit pas empêcher
  l'envoi d'une alerte factuelle HT.
- L'identifiant, le statut HT explicite, le score et un horodatage valide
  restent indispensables.
- Le service de production désactive actuellement les appels facultatifs
  (statistiques, événements, compositions, absences) pour préserver le quota
  gratuit API-Football. Le runner conserve la capacité de les activer dès
  qu'un quota/provider complémentaire est disponible.
- En cas d'erreur du moteur, l'alerte HT peut être envoyée avec
  `prediction_error`; aucune probabilité n'est fabriquée.

## Quota API et compromis de surveillance
Le plan gratuit API-Football est limité en requêtes quotidiennes. Le service
est donc configuré par défaut à un appel de liste live toutes les 15 minutes
(au plus 96 appels/jour), plus une vérification de résultat toutes les 12 h
(au plus 2 appels/jour, un match par cycle). Cela approche 98 appels/jour
avant les éventuelles reprises ou erreurs: ce n'est pas une garantie de
respect du quota en cas de redémarrages.
Une cadence de 15 minutes peut manquer certains passages HT selon le moment
où le fournisseur met à jour le statut. Une surveillance réellement fréquente
et des enrichissements complets nécessitent un fournisseur gratuit avec un
quota adapté, ou un quota supérieur. Ne pas réduire l'intervalle sans vérifier
le budget de requêtes disponible.

Variables configurables:
- `FPI_LIVE_POLL_SECONDS` (minimum effectif: 900 secondes)
- `FPI_RESULT_CHECK_INTERVAL_SECONDS` (minimum effectif: 43 200 secondes)

## Déduplication
`InMemoryDeliveryStore` sert aux tests et au développement uniquement.
En production, le service utilise `PostgresDeliveryStore(DATABASE_URL)` après
application de la migration
`20261130140000_halftime_notification_outbox.sql`.
Le verrou PostgreSQL est unique par match et type/version de notification;
un bail de 5 minutes permet de reprendre un traitement abandonné après crash.

## Archivage et résultats finaux
Les observations HT et analyses sont archivées dans
`halftime_prediction_archive`. Le vérificateur récupère les résultats FT,
AET ou PEN par identifiant exact du fournisseur. L'API ne donnant pas l'heure
exacte du coup de sifflet final, le système conserve `result_checked_at`
(heure de consultation) et ne renseigne pas artificiellement `finished_at`.
L'archive HT est marquée comme créée alors que le statut était HT explicite.
Les lignes sans probabilités valides restent exclues de l'évaluation statistique.

## Activation
Le code du service est présent, mais aucun service permanent n'est activé par
ces commits. Le démarrage en production exige:
- les secrets serveur `API_FOOTBALL_KEY`, `TELEGRAM_BOT_TOKEN`,
  `TELEGRAM_CHAT_ID` et `DATABASE_URL`;
- l'application des migrations FPI dans le projet Supabase FPI indépendant;
- un hébergement avec processus permanent et journaux accessibles.

Ne jamais placer les secrets dans le dépôt public ni les transmettre dans
une conversation.

## Diagnostic des cycles
Chaque cycle écrit maintenant des journaux avec:
- le nombre de fixtures reçues et de candidats explicitement à la mi-temps;
- l'horodatage UTC du cycle;
- le décompte des résultats: `sent`, `duplicate`, `failed` ou `skipped`;
- le détail des traitements échoués ou ignorés.

Interprétation opérationnelle:
- `fixtures=0`: le flux principal ne renvoie aucune rencontre; vérifier la clé,
  le fournisseur et la réponse API.
- `fixtures>0 halftime_candidates=0`: aucune rencontre n'est explicitement
  marquée HT au moment du contrôle; cela ne prouve pas qu'aucune rencontre
  n'est réellement à la pause.
- `sent`: alerte Telegram envoyée; cela ne signifie pas qu'une prédiction
  probabiliste validée existe.
- `duplicate`: alerte déjà traitée pour ce match/version.
- `failed`: traitement à examiner; le verrou est libéré pour permettre une reprise.
