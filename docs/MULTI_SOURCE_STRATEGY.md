# FPI — Stratégie multi-fournisseurs sans abonnement

## Sources candidates (activation facultative)
- API-Football : couverture fonctionnelle large, quota gratuit publié de 100 requêtes/jour.
- football-data.org : compétitions gratuites ciblées, scores différés et 10 appels/minute selon son offre Free.
- Sportmonks : offre gratuite limitée à la Danish Superliga et à la Scottish Premiership.
- StatsBomb Open Data : archives de recherche pour certaines compétitions/matches, pas un flux universel ni temps réel.

Les limites et compétitions doivent être revérifiées avant chaque déploiement : elles peuvent changer.

## Architecture
Chaque adaptateur doit produire un contrat commun `{"items": [ ... ]}`. La réponse brute doit être conservée séparément avec fournisseur, horodatage UTC, identifiant source et empreinte SHA-256. Ne jamais supposer que deux identifiants de fournisseurs désignent le même match ou joueur sans table de correspondance vérifiée.

L'agrégateur:
- interroge les fournisseurs disponibles en parallèle;
- isole les pannes et délais d'attente;
- fusionne uniquement sur une identité stable;
- conserve la provenance de chaque observation;
- signale les divergences champ par champ;
- ne choisit pas automatiquement une valeur conflictuelle.

## Important
Les adaptateurs API-Football et football-data.org sont des points de départ réseau, mais leurs réponses ne sont pas encore traduites en objets canoniques complets. L'agrégateur attend des objets normalisés et ne doit pas être branché sur le moteur prédictif avant la normalisation et les tests de couverture. StatsBomb Open Data est une archive ciblée. Aucune collecte réelle n'est active tant que des clés gratuites ne sont pas fournies et qu'un stockage n'est pas déployé.

## Activation locale
Copier les noms de variables depuis `.env.example` dans un gestionnaire de secrets ou environnement local. Ne jamais committer de vraies clés.
