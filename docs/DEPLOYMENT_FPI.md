# Mise en service FPI — procédure contrôlée

Ce document concerne exclusivement le projet Supabase dédié à FPI. Ne jamais réutiliser le projet, les clés ou les tables de BPI Basketball.

## État réel
- Le dépôt GitHub et le workflow CI existent.
- Les tests Python configurés dans GitHub Actions ont réussi sur les deux derniers commits contrôlés.
- Les migrations SQL sont versionnées, mais ne sont PAS encore appliquées à une base Supabase.
- Aucun fournisseur football/cotes n'est encore connecté ; aucune collecte réelle n'a commencé.
- L'apprentissage reste désactivé par défaut et ne doit pas être activé automatiquement au seuil de 100 matchs.

## Étape A — créer le projet isolé
1. Créer un nouveau projet Supabase nommé par exemple `fpi-production`.
2. Choisir une région adaptée et conserver les identifiants dans un gestionnaire de secrets.
3. Ne pas connecter ce projet à BPI.
4. Ne jamais mettre la clé `service_role` dans Streamlit, dans le navigateur, dans GitHub ou dans un fichier commité.

## Étape B — appliquer les migrations dans l'ordre
Dans le SQL Editor du nouveau projet FPI, exécuter séparément et dans cet ordre :
1. `supabase/migrations/001_initial_schema.sql`
2. `supabase/migrations/20261130103000_secure_tables_and_learning_gate.sql`
3. `supabase/migrations/20261130104500_validate_match_team_links_and_results.sql`

Si une migration échoue, arrêter immédiatement. Ne pas poursuivre avec les suivantes et ne pas supprimer les protections RLS pour contourner l'erreur. Corriger d'abord la migration puis recommencer selon l'état réel de la base.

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

Résultat attendu : 18 tables avec `rowsecurity = true`, une ligne dans `learning_gate` avec `learning_enabled = false`, et trois fonctions listées.

Vérifier aussi dans Supabase **Security Advisor** qu'aucune table exposée n'est accessible publiquement. À ce stade, l'absence de politiques client est intentionnelle : l'application ne doit pas interroger directement la base avec une clé publique.

## Étape D — secrets et hébergement
- Héberger le backend dans un environnement serveur de confiance.
- Définir les variables depuis un gestionnaire de secrets : `SUPABASE_URL`, `SUPABASE_SERVICE_ROLE_KEY`, les clés du fournisseur football et du fournisseur de cotes.
- La clé `service_role` ne doit jamais être utilisée dans le code exécuté dans le navigateur.
- N'activer les notifications Telegram qu'après validation des prédictions et du canal.
- Ne renseigner aucun fournisseur tant que ses conditions d'utilisation, quotas, couverture des compétitions, historique, compositions et blessures ne sont pas vérifiés.

## Critères de sortie de cette étape
La base n'est considérée prête que lorsque les trois migrations ont été appliquées sans erreur, les contrôles SQL sont conformes, le Security Advisor est vérifié et les secrets sont configurés côté serveur. Cela ne signifie pas que le moteur prédictif ou la collecte sont opérationnels.

## Étape suivante après mise en service de la base
Construire les adaptateurs de collecte avec stockage des réponses brutes, horodatage, source, déduplication et journal d'ingestion ; commencer en mode observation sans publier de pronostics.
