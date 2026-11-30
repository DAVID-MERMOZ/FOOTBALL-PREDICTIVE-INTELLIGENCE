# Exécution du module mi-temps

Le module est orchestré par `fpi.live.runner.HalfTimeRunner`. Le service prêt à configurer est lançable avec `python -m fpi.live.service` et utilise l'adaptateur API-Football ainsi que Telegram.
Il reçoit deux fonctions d'accès aux données (liste live et enrichissements),
un notifier et, en production, un dépôt de déduplication persistant.

## Politique de disponibilité
- La panne ou l'absence de chaque ressource facultative (statistics, events,
  lineups, absences) est isolée et n'empêche pas l'analyse ni le message.
- L'identifiant, le statut HT explicite et le score restent indispensables.
- Le runner retourne un résultat par match et libère le verrou après échec
  pour permettre une nouvelle tentative.
- Le cycle par défaut conseillé est de 60 secondes; minimum accepté: 15 secondes.

## Déduplication
`InMemoryDeliveryStore` sert aux tests et au développement uniquement.
En production, utiliser `PostgresDeliveryStore(DATABASE_URL)` après avoir
appliqué la migration `20261130140000_halftime_notification_outbox.sql`.
Le verrou PostgreSQL est unique par match et type/version de notification;
un bail de 5 minutes permet de reprendre un traitement abandonné après crash.
La migration n'a pas été appliquée à un projet Supabase dans le cadre de ces commits.

## Limites d'activation
Le code d'orchestration et l'envoi Telegram sont présents, mais aucun service
permanent n'est activé par ce commit. Le démarrage en production exige:
fournisseur live compatible, secrets serveur, migration Supabase appliquée,
et un processus d'exécution permanent. Ne pas placer les secrets dans le dépôt.
