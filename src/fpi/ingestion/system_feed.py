class SystemFeed:
    def fetch(self, **params):
        raise NotImplementedError(
            "Définir et valider émetteur, protocole, champs, fréquence et droits du flux system."
        )
