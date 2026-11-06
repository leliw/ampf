from collections.abc import Callable
from typing import TYPE_CHECKING, override

from pydantic import BaseModel

from ampf.base import BaseBlobMetadata
from ampf.base.base_async_blob_storage import BaseAsyncBlobStorage
from ampf.base.base_async_factory import BaseAsyncFactory

from .azure_config import AzureConfig

if TYPE_CHECKING:
    from azure.cosmos.aio import CosmosClient, DatabaseProxy

    from .azure_async_storage import AzureAsyncStorage
    from .azure_factory import AzureFactory


class AzureAsyncFactory(BaseAsyncFactory):
    def __init__(self, config: AzureConfig):
        super().__init__()
        self.config = config
        self._client: CosmosClient | None = None
        self._database: DatabaseProxy | None = None

    @override
    def get_sync_factory(self) -> "AzureFactory":
        from .azure_factory import AzureFactory

        return AzureFactory(self.config)

    @property
    def client(self) -> "CosmosClient":
        if self._client is None:
            from azure.cosmos.aio import CosmosClient

            self._client = CosmosClient(
                url=self.config.cosmos_endpoint,
                credential=self.config.cosmos_key,
            )
        return self._client

    @property
    def database(self) -> "DatabaseProxy":
        if self._database is None:
            self._database = self.client.get_database_client(self.config.cosmos_database)
        return self._database

    @override
    def create_storage[T: BaseModel](
        self,
        collection_name: str,
        clazz: type[T],
        key: str | Callable[[T], str] | None = None,
    ) -> "AzureAsyncStorage[T]":
        from .azure_async_storage import AzureAsyncStorage

        return AzureAsyncStorage(collection_name=collection_name, clazz=clazz, database=lambda: self.database, key=key)

    @override
    def create_blob_storage[T: BaseBlobMetadata](
        self,
        collection_name: str | None = None,
        clazz: type[T] | None = None,
        content_type: str | None = None,
        bucket_name: str | None = None,
    ) -> BaseAsyncBlobStorage[T]:
        raise NotImplementedError

    async def aclose(self) -> None:
        """Close the Cosmos client owned by this factory."""
        if self._client is not None:
            await self._client.close()
            self._client = None
            self._database = None
