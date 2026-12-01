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
est donc configuré par défaut à un appel de liste live toutes les 20 minutes (au plus 72 appels/jour), plus
une vérification de résultats toutes les 12 h (au plus 2 cycles/jour, jusqu'à
5 matchs par cycle, soit au plus 10 appels de résultats par jour). Un compteur PostgreSQL atomique limite tous les appels de ce
service à 90 par jour UTC et conserve le décompte après redémarrage. Les 10
requêtes restantes constituent une marge de sécurité; les autres processus
utilisant la même clé API ne sont toutefois pas comptabilisés.
La garde bloque l'appel réseau dès que le budget interne est atteint. Une
cadence de 20 minutes peut manquer certains passages HT selon le moment où le
fournisseur met à jour le statut. Une surveillance plus fréquente et des
enrichissements complets nécessitent un fournisseur supplémentaire réellement
compatible avec les besoins live ou un quota supérieur. Ne pas réduire
l'intervalle sans revoir le budget.

Variables configurables:
- `FPI_LIVE_POLL_SECONDS` (minimum effectif: 1 200 secondes)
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
`halftime_prediction_archive`. Le vérificateur récupère jusqu'à 5 résultats par cycle, pour les statuts FT,
AET ou PEN, par identifiant exact du fournisseur. Après chaque tentative,
il enregistre l'heure du contrôle et incrémente le compteur de tentatives,
y compris si le match n'est pas terminé ou si l'appel échoue. Le tri par
ancienneté du dernier contrôle fait tourner la file afin qu'un match non
terminé ne bloque pas durablement les autres. L'API ne donnant pas l'heure
exacte du coup de sifflet final, le système conserve `result_checked_at`
(heure de consultation) et ne renseigne pas artificiellement `finished_at`.
L'archive HT est marquée comme créée alors que le statut était HT explicite.
Les lignes sans probabilités valides restent exclues de l'évaluation statistique.

## Activation
Le code du service est présent, mais aucun service permanent n'est activé par
ces commits. Le démarrage en production exige:
- les secrets serveur `API_FOOTBALL_KEY`, `TELEGRAM_BOT_TOKEN`,
  `TELEGRAM_CHAT_ID` et `DATABASE_URL`;
- l'application, dans l'ordre, des migrations FPI du projet Supabase indépendant. Au démarrage, le précontrôle vérifie les tables `provider_daily_request_usage`, `notification_deliveries` et `halftime_prediction_archive` et arrête le service avec la liste des tables manquantes;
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


## Archive d'apprentissage et récupération facile

Chaque rencontre traitée à la mi-temps est conservée dans deux couches
complémentaires:
- `halftime_prediction_archive`: suivi opérationnel et rapprochement du
  résultat final par identifiant canonique;
- `fpi_prediction_archive`: copie structurée et append-only du contexte,
  de l'analyse, de la prédiction, des probabilités, de la version du modèle,
  de l'identifiant d'évaluation et des sources/horodatages.

L'écriture dans les deux tables est faite dans la même transaction PostgreSQL.
Une clé stable `match_key + phase + model_id + model_version` évite de créer
plusieurs lignes pour la même prédiction et la même version du modèle.
Les résultats ne sont pas rapprochés par le seul nom des équipes: la vue
`fpi_learning_dataset` relie l'archive des prédictions à l'archive de résultats
avec l'identifiant canonique `match_key`. Les probabilités absentes restent
NULL; aucune valeur n'est inventée. Les lignes sans prédiction peuvent être
conservées avec leur statut de traitement, mais ne deviennent pas des exemples
probabilistes d'apprentissage.

Après application de la migration
`20261201170000_fpi_prediction_learning_archive.sql`, toutes les lignes sont
consultables dans Supabase via la vue `fpi_learning_dataset`. Il suffit de
l'ouvrir dans Table Editor puis d'utiliser Export/Download CSV. La vue expose
les prédictions, le contexte et, lorsqu'il est vérifié, le score final et
l'issue réelle. Le script permet aussi une exportation locale:

```bash
python scripts/export_learning_dataset.py --format csv
python scripts/export_learning_dataset.py --format json --output fpi_dataset.json
```

Le script lit `DATABASE_URL` depuis l'environnement et ne contient aucun
secret. Conserver les exports bruts; filtrer pour l'entraînement uniquement
les lignes avec `result_verified=true`, un résultat réel renseigné et des
probabilités présentes. Ne jamais mélanger des prédictions expérimentales
sans probabilités avec les exemples évaluables.
