from collections.abc import AsyncGenerator
from typing import Any
from uuid import UUID
from warnings import deprecated

from pydantic import BaseModel, TypeAdapter

from ampf.base.base_async_collection_storage import BaseAsyncCollectionStorage
from ampf.base.exceptions import KeyNotExistsException


class ReadService[R: BaseModel, H: BaseModel]:
    def __init__(
        self,
        storage: BaseAsyncCollectionStorage[R],
        record_class: type[R] | TypeAdapter[R],
        header_class: type[H],
        parent_ids: dict[str, Any] | None = None,
    ) -> None:
        self.storage = storage
        self.record_class = record_class
        self.record_adapter: TypeAdapter[R] = (
            record_class if isinstance(record_class, TypeAdapter) else TypeAdapter(record_class)
        )
        self.header_class = header_class
        self.parent_ids = dict(parent_ids or {})

    def record_to_header(self, record: R) -> H:
        return self.header_class.model_validate(record.model_dump(), extra="ignore")

    async def get_headers(self, ids: list[UUID] | None = None) -> AsyncGenerator[H]:
        if ids is None:
            collection = self.storage
            for k, v in self.parent_ids.items():
                collection = collection.where(k, "==", v)
            async for record in collection.get_all():
                yield self.record_to_header(record)
        else:
            for record_id in ids:
                try:
                    record = await self.get(record_id)
                    yield self.record_to_header(record)
                except KeyNotExistsException:
                    pass

    def check_parent_ids(self, r: R) -> bool:
        for k, v in self.parent_ids.items():
            if getattr(r, k) != v:
                return False
        return True

    @deprecated("Use get_headers()")
    async def get_rows(self, ids: list[UUID] | None = None) -> AsyncGenerator[H]:
        async for header in self.get_headers(ids):
            yield header

    async def get(self, record_id: UUID) -> R:
        ret = await self.storage.get(record_id)
        if not self.check_parent_ids(ret):
            raise KeyNotExistsException(f"Record {record_id} does not exist")
        return ret
