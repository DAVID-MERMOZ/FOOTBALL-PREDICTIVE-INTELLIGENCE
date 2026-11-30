# FPI — Football Predictive Intelligence

Projet indépendant de collecte, d'analyse et de prédiction du football.

## État initial
Cette première installation dépose uniquement le socle documentaire. Les fournisseurs de données, moteurs prédictifs, notifications et automatisations ne sont pas encore connectés.

## Principes
- Séparation stricte du projet BPI Basketball.
- Traçabilité des sources et horodatage des données.
- Conservation des versions successives des compositions, absences, tactiques et cotes.
- Aucun entraînement ni ajustement avant 100 matchs terminés et vérifiés.
- Le seuil de 100 matchs ne déclenche jamais un apprentissage automatique : une évaluation documentée et une approbation distincte seront nécessaires.

## Déploiement
Consulter [la procédure de mise en service contrôlée](docs/DEPLOYMENT_FPI.md). Les migrations SQL ne doivent être appliquées que dans un projet Supabase dédié à FPI.

## Sécurité
Ne jamais publier de secrets, clés API, identifiants Supabase ou jetons Telegram. Utiliser des variables d'environnement et garder `.env` hors Git.

## Étapes
1. Installer et tester le squelette.
2. Valider le schéma de données et la sécurité RLS.
3. Choisir les fournisseurs de données football et de cotes.
4. Implémenter les collecteurs et contrôles qualité.
5. Construire et évaluer le moteur pré-match.
6. Construire ensuite le module live/mi-temps.
