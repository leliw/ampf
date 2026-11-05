from typing import Protocol


class AzureConfig(Protocol):
    cosmos_endpoint: str
    cosmos_key: str
    cosmos_database: str
