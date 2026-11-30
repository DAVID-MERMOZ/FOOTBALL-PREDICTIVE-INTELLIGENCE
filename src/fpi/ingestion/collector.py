class FootballCollector:
    def __init__(self, provider):
        self.provider = provider

    async def fetch_fixtures(self, **params):
        raise NotImplementedError("Sélectionner et valider le fournisseur football.")

    async def fetch_lineups_squads_absences(self, **params):
        raise NotImplementedError("Le connecteur compositions/absences reste à implémenter.")

    async def fetch_match_events_statistics(self, **params):
        raise NotImplementedError("Le connecteur événements/statistiques reste à implémenter.")

    async def fetch_final_results(self, **params):
        raise NotImplementedError("Le connecteur résultats reste à implémenter.")
