# Mise en service FPI — procédure contrôlée

Ce document concerne exclusivement le projet Supabase dédié à FPI. Ne jamais réutiliser le projet, les clés ou les tables de BPI Basketball.

## État réel
- Le dépôt GitHub et le workflow CI existent.
- Les runs CI 98 à 105 sont terminés avec succès. Le run 103 a notamment validé la construction de l'image Docker ; les runs 104 et 105 ont validé les mises à jour de documentation.
- Le service mi-temps, l'archivage, la vérification des résultats et la protection de quota sont implémentés dans le dépôt.
- Les migrations SQL sont versionnées. L'état de leur application doit être confirmé dans le projet Supabase FPI.
- Aucune clé API/Telegram ni connexion de production n'a été configurée ; aucune collecte réelle ni notification n'est confirmée.
- Le service réserve au maximum 90 appels API-Football par jour UTC en base. Avec une vérification live toutes les 20 minutes, jusqu'à 72 appels/jour sont réservés à la détection ; la vérification des résultats et d'éventuelles requêtes externes consomment aussi ce budget.
- Les enrichissements HT (statistiques, événements, compositions, absences) sont volontairement désactivés dans le runtime actuel (`optional_resources=()`) pour protéger le quota gratuit. L'alerte initiale est donc factuelle : équipes, score et statut HT ; elle ne constitue pas une analyse statistique.
- L'apprentissage reste désactivé par défaut et ne doit pas être activé automatiquement au seuil de 100 matchs.

## Étape A — créer le projet isolé
1. Créer un nouveau projet Supabase nommé par exemple `fpi-production`.
2. Choisir une région adaptée et conserver les identifiants dans un gestionnaire de secrets.
3. Ne pas connecter ce projet à BPI.
4. Ne jamais mettre la clé `service_role` dans Streamlit, dans le navigateur, dans GitHub ou dans un fichier commité.

## Étape B — appliquer les migrations dans l'ordre

**Méthode simplifiée pour une base FPI toute neuve :** ouvrir le fichier `supabase/FPI_SETUP_ALL.sql` dans GitHub, copier son contenu complet, le coller dans le SQL Editor du projet Supabase FPI, puis exécuter une seule fois. Ce fichier regroupe les migrations ci-dessous dans leur ordre exact. Il est réservé à une base neuve : ne pas le relancer si une migration a déjà été appliquée.

**Méthode manuelle :** dans le SQL Editor du nouveau projet FPI, exécuter séparément et dans cet ordre :
1. `supabase/migrations/001_initial_schema.sql`
2. `supabase/migrations/20261130103000_secure_tables_and_learning_gate.sql`
3. `supabase/migrations/20261130104500_validate_match_team_links_and_results.sql`
4. `supabase/migrations/20261130140000_halftime_notification_outbox.sql`
5. `supabase/migrations/20261130150000_halftime_prediction_archive.sql`
6. `supabase/migrations/20261130153000_halftime_archive_source_fixture.sql`
7. `supabase/migrations/20261130160000_halftime_archive_validation_timestamps.sql`
8. `supabase/migrations/20261130170000_provider_daily_request_usage.sql`\n9. `supabase/migrations/20261201100000_learning_gate_count_halftime_archive.sql`

Si une migration échoue, arrêter immédiatement. Ne pas poursuivre avec les suivantes et ne pas supprimer les protections RLS pour contourner l'erreur. Corriger d'abord la migration puis recommencer selon l'état réel de la base.

La migration 9 met à jour le verrou d'apprentissage : il reconnaît les résultats vérifiés de `halftime_prediction_archive` sans additionner aveuglément cette table à `match_results` (pour éviter de compter deux fois un match). Pour une base FPI déjà initialisée avec les huit premières migrations, exécuter uniquement la migration 9 dans le SQL Editor. Ne pas relancer le fichier consolidé sur une base existante.\n\nLe service vérifie au démarrage la présence des trois tables runtime `notification_deliveries`, `halftime_prediction_archive` et `provider_daily_request_usage`. Ce contrôle ne remplace pas les vérifications complètes ci-dessous.

## Étape C — contrôles SQL après migration
Exécuter ces requêtes en lecture seule dans le SQL Editor :

```sql
-- Les 18 tables doivent avoir RLS activé.
select schemaname, tablename, rowsecurity
from pg_tables
where schemaname = 'public'
order by tablename;

-- Le verrou doit exister et rester désactivé.
select id, required_verified_matches, learning_enabled, approved_evaluation_id
from public.learning_gate;

-- Les trois fonctions de contrôle doivent exister.
select routine_name
from information_schema.routines
where routine_schema = 'public'
  and routine_name in (
    'fpi_guard_learning_gate',
    'fpi_validate_match_team',
    'fpi_validate_verified_result'
  )
order by routine_name;
```

Résultat attendu : les tables du schéma initial ont `rowsecurity = true`, une ligne dans `learning_gate` avec `learning_enabled = false`, et les trois fonctions sont listées. Les tables runtime ajoutées ensuite doivent également avoir RLS activé.

Vérifier aussi dans Supabase **Security Advisor** qu'aucune table exposée n'est accessible publiquement. À ce stade, l'absence de politiques client est intentionnelle : l'application ne doit pas interroger directement la base avec une clé publique.

## Étape D — secrets et hébergement
- Héberger le backend dans un environnement serveur de confiance.
- Définir côté serveur `DATABASE_URL`, `API_FOOTBALL_KEY`, `TELEGRAM_BOT_TOKEN` et `TELEGRAM_CHAT_ID`. Les variables Supabase nécessaires à l'application Streamlit restent distinctes.
- La clé `service_role` ne doit jamais être utilisée dans le code exécuté dans le navigateur.
- N'activer les notifications Telegram qu'après validation des prédictions et du canal.
- Ne renseigner aucun fournisseur tant que ses conditions d'utilisation, quotas, couverture des compétitions, historique, compositions et blessures ne sont pas vérifiés.

## Alternative sans serveur permanent : GitHub Actions planifié

Le dépôt inclut deux workflows ponctuels :
- `.github/workflows/fpi-live-monitor.yml` : une vérification live toutes les 20 minutes ;
- `.github/workflows/fpi-result-verifier.yml` : vérification des résultats deux fois par jour.

Ils utilisent le même code, la même base PostgreSQL et le même compteur de quota persistant que le service Docker. Chaque exécution démarre, effectue un cycle, puis s'arrête : aucun processus n'a besoin de rester allumé. Cela peut éviter un hébergeur permanent payant, mais ce n'est pas une garantie de surveillance en temps réel : GitHub peut retarder les tâches planifiées, et les workflows planifiés d'un dépôt public peuvent être désactivés après 60 jours sans activité du dépôt. Les workflows doivent aussi être autorisés dans l'onglet Actions.

Avant utilisation, ajouter ces quatre secrets dans **Settings → Secrets and variables → Actions** du dépôt :
- `DATABASE_URL`
- `API_FOOTBALL_KEY`
- `TELEGRAM_BOT_TOKEN`
- `TELEGRAM_CHAT_ID`

Ne jamais mettre ces valeurs dans les fichiers du dépôt. Appliquer d'abord les huit migrations Supabase et vérifier que le précontrôle de schéma réussit. Ensuite, lancer manuellement chaque workflow avec **Actions → Run workflow** pour tester. Le premier cycle réussi doit apparaître dans les journaux ; une alerte Telegram ne peut être confirmée qu'avec un match réellement à la mi-temps.

Le quota configuré est de 90 appels/jour : la cadence planifiée vise environ 72 appels live/jour, plus deux vérifications de résultats. Les retards, relances manuelles et autres consommateurs de la même clé peuvent atteindre le plafond ; le compteur en base bloque alors les appels supplémentaires. Les statistiques, événements, compositions et absences restent désactivés dans ce mode pour préserver le quota.

## Déploiement conteneurisé

Le dépôt fournit un `Dockerfile` pour exécuter le surveillant mi-temps comme processus serveur :
- construire l'image depuis la racine du dépôt ;
- définir les variables secrètes `DATABASE_URL`, `API_FOOTBALL_KEY`, `TELEGRAM_BOT_TOKEN` et `TELEGRAM_CHAT_ID` dans le gestionnaire de secrets de l'hébergeur ;
- lancer le conteneur sans commande de remplacement (commande par défaut : `python -m fpi.live.service`) ;
- activer le redémarrage automatique en cas d'arrêt et conserver les journaux.

Le conteneur ne contient aucune clé. Il ne rend pas, à lui seul, le service actif : il faut un hébergeur qui maintient les processus de fond éveillés. Un hébergement gratuit qui met le conteneur en veille n'est pas adapté à la surveillance des mi-temps.

## Critères de sortie de cette étape
La base n'est considérée prête que lorsque les huit migrations ont été appliquées sans erreur, les contrôles SQL sont conformes, le Security Advisor est vérifié et les secrets sont configurés côté serveur. Cela ne signifie pas que le moteur prédictif ou la collecte sont opérationnels.

## Étape suivante après mise en service de la base
Déployer le processus permanent `python -m fpi.live.service` avec journaux accessibles. La cadence est au minimum 20 minutes, le contrôle des résultats toutes les 12 heures et le quota API-Football est plafonné à 90 appels/jour dans la base. Tester d'abord avec des secrets valides et un match réel en période HT ; ne pas annoncer le service comme actif avant réception d'une alerte vérifiée.
