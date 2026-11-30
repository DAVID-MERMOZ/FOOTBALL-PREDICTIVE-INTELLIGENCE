# Politique de données du module mi-temps

## Principe non bloquant

Le pipeline mi-temps distingue strictement les données indispensables des données
d'enrichissement. L'absence d'une donnée secondaire ne doit jamais, à elle seule,
empêcher la construction du contexte, l'appel du prédicteur ou l'envoi d'une
notification.

### Données indispensables (bloquantes)
- Identifiant canonique du match.
- Statut explicitement reconnu comme mi-temps (HT).
- Score domicile/extérieur valide à la mi-temps.
- Horodatage avec fuseau horaire, normalisé en UTC.

### Données facultatives (non bloquantes)
- Statistiques détaillées (tirs, possession, corners, etc.).
- Événements, cartons et remplacements.
- Compositions, remplaçants et absences.
- Données tactiques et métriques individuelles.
- Cotes.

Chaque donnée disponible est conservée avec sa provenance et son horodatage
dans les couches d'ingestion. Le contexte expose les champs manquants et un
indicateur de couverture; ces informations servent à nuancer l'analyse, pas à
bloquer le pipeline. Un prédicteur doit accepter les champs facultatifs absents
et adapter son niveau de confiance ou déclarer une sortie indisponible.

## Sécurité prédictive

Les données facultatives manquantes ne justifient pas un NO BET automatique.
En revanche, aucun score, probabilité ou conseil ne doit être inventé. Tant
qu'aucun modèle mi-temps n'a passé une évaluation indépendante documentée et
n'a été explicitement approuvé, le système retourne `no_validated_model`
plutôt que des probabilités fictives.

## Notification

La notification opérationnelle doit pouvoir signaler le score et l'état du
modèle même avec des statistiques partielles. Les champs secondaires absents
peuvent être mentionnés comme non disponibles; ils ne sont pas une condition
d'envoi. Seules les erreurs sur les données indispensables, une incohérence
critique du match ou l'échec technique de livraison peuvent suspendre l'envoi.
