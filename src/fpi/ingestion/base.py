from typing import Any, Protocol


class DataProvider(Protocol):
    name: str

    async def fetch(self, resource: str, **params: Any) -> dict[str, Any]:
        ...
