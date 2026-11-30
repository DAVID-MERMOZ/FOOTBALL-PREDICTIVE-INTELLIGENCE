# FPI — Football Predictive Intelligence

Projet indépendant de collecte, d'analyse et de prédiction du football.

## État du projet
Le dépôt contient les collecteurs multi-sources, les fondations de l'analyse pré-match, le module de détection HT, l'envoi Telegram, l'archivage et la vérification des résultats, ainsi que les contrôles de validation statistique et de quota API. Les exécutions CI jusqu'au run 111 sont terminées avec succès, y compris les tests Python et la construction Docker.

Le service de production n'est toutefois pas encore activé : les migrations restent à appliquer au Supabase FPI, les secrets doivent être configurés dans GitHub Actions ou sur un hébergement serveur et un test réel de bout en bout reste nécessaire. Aucun pronostic probabiliste validé n'est actuellement annoncé.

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

## Prochaines étapes opérationnelles
1. Créer le projet Supabase FPI indépendant et appliquer le script consolidé `supabase/FPI_SETUP_ALL.sql` une seule fois.
2. Configurer les secrets API-Football, Telegram et PostgreSQL sur l'hébergement.
3. Configurer puis déclencher manuellement les workflows GitHub Actions planifiés, ou déployer `python -m fpi.live.service` comme processus permanent.
4. Vérifier une détection HT et une notification Telegram réelles.
5. Compléter les données pré-match et les fournisseurs complémentaires, puis évaluer le modèle avant toute activation.
