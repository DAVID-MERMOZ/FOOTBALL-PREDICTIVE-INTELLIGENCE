class OddsCollector:
    def __init__(self, provider):
        self.provider = provider

    async def fetch_odds(self, **params):
        raise NotImplementedError("Fournisseur de cotes non sélectionné.")
