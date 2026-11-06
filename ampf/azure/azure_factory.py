from collections.abc import Callable
from typing import TYPE_CHECKING, override

from pydantic import BaseModel

from ampf.base import BaseBlobMetadata, BaseBlobStorage, BaseFactory
from ampf.base.base_storage import BaseStorage

from .azure_config import AzureConfig

if TYPE_CHECKING:
    from azure.cosmos import CosmosClient, DatabaseProxy


class AzureFactory(BaseFactory):
    def __init__(self, config: AzureConfig):
        super().__init__()
        self.config = config
        self._client: CosmosClient | None = None
        self._database: DatabaseProxy | None = None

    @property
    def client(self) -> "CosmosClient":
        if not self._client:
            from azure.cosmos import CosmosClient

            self._client = CosmosClient(url=self.config.cosmos_endpoint, credential=self.config.cosmos_key)
        return self._client

    @property
    def database(self) -> "DatabaseProxy":
        if not self._database:
            self._database = self.client.get_database_client(self.config.cosmos_database)
        return self._database

    @override
    def create_storage[T: BaseModel](
        self,
        collection_name: str,
        clazz: type[T],
        key: str | Callable[[T], str] | None = None,
    ) -> BaseStorage[T]:
        from ampf.azure.azure_storage import AzureStorage

        return AzureStorage(collection_name=collection_name, clazz=clazz, database=lambda: self.database, key=key)

    @override
    def create_blob_storage[T: BaseBlobMetadata](
        self,
        collection_name: str | None = None,
        clazz: type[T] | None = None,
        content_type: str | None = None,
        bucket_name: str | None = None,
    ) -> BaseBlobStorage[T]:
        raise NotImplementedError
