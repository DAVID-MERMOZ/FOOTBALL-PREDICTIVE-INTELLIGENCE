import asyncio

from fpi.data.provider_quota import PostgresDailyQuotaGuard, QuotaGuardedProvider


def test_quota_guard_refuses_request_when_daily_budget_is_exhausted():
    class Provider:
        def __init__(self):
            self.calls = 0

        async def fetch(self, resource, **params):
            self.calls += 1
            return {"items": []}

    async def scenario():
        guard = PostgresDailyQuotaGuard("postgresql://unused", daily_limit=90)
        guard.reserve = exhausted
        provider = Provider()
        guarded = QuotaGuardedProvider(provider, guard)
        try:
            await guarded.fetch("fixtures", live="all")
        except RuntimeError as exc:
            assert "Quota quotidien" in str(exc)
        else:
            raise AssertionError("La requête aurait dû être bloquée")
        assert provider.calls == 0

    async def exhausted():
        return False

    asyncio.run(scenario())


def test_quota_guard_allows_reserved_request():
    class Provider:
        async def fetch(self, resource, **params):
            return {"items": [{"status": "HT"}]}

    async def scenario():
        guard = PostgresDailyQuotaGuard("postgresql://unused", daily_limit=90)
        async def allowed():
            return True
        guard.reserve = allowed
        result = await QuotaGuardedProvider(Provider(), guard).fetch("fixtures", live="all")
        assert result["items"][0]["status"] == "HT"

    asyncio.run(scenario())


def test_startup_preflight_propagates_missing_migration_error():
    async def scenario():
        guard = PostgresDailyQuotaGuard("postgresql://unused", daily_limit=90)

        def missing_migrations():
            raise RuntimeError("Migrations Supabase FPI manquantes: notification_deliveries")

        guard._check_ready_sync = missing_migrations
        try:
            await guard.check_ready()
        except RuntimeError as exc:
            assert "notification_deliveries" in str(exc)
        else:
            raise AssertionError("Le démarrage aurait dû signaler la migration manquante")

    asyncio.run(scenario())
