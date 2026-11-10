from collections.abc import AsyncGenerator
from copy import copy
from datetime import UTC, datetime
from typing import Any
from uuid import UUID
from warnings import deprecated

from pydantic import BaseModel, TypeAdapter

from ampf.base.base_async_collection_storage import BaseAsyncCollectionStorage
from ampf.base.exceptions import KeyNotExistsException


class CRUDService[R: BaseModel, H: BaseModel, C: BaseModel, U: BaseModel]:
    def __init__(
        self,
        storage: BaseAsyncCollectionStorage[R],
        record_class: type[R] | TypeAdapter[R],
        header_class: type[H],
        create_class: type[C] | None = None,
        update_class: type[U] | None = None,
        parent_ids: dict[str, Any] | None = None,
    ) -> None:
        self.storage = storage
        self.record_class = record_class
        self.record_adapter: TypeAdapter[R] = (
            record_class if isinstance(record_class, TypeAdapter) else TypeAdapter(record_class)
        )
        self.header_class = header_class
        self.create_class = create_class
        self.update_class = update_class
        self.parent_ids = dict(parent_ids or {})

    def record_to_header(self, record: R) -> H:
        return self.header_class.model_validate(record.model_dump(), extra="ignore")

    def create_to_record(self, value_create: C) -> R:
        if self.parent_ids:
            value_dict = {**value_create.model_dump(), **self.parent_ids}
        else:
            value_dict = value_create.model_dump()
        return self.record_adapter.validate_python(value_dict, extra="forbid")

    async def get_headers(self, ids: list[UUID] | None = None) -> AsyncGenerator[H]:
        if ids is None:
            collection = self.storage
            for k, v in self.parent_ids.items():
                collection = collection.where(k, "==", v)
            async for crud_record in collection.get_all():
                yield self.record_to_header(crud_record)
        else:
            for record_id in ids:
                try:
                    crud_record = await self.get(record_id)
                    yield self.record_to_header(crud_record)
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

    async def create(self, value_create: C | R) -> R:
        if self.create_class is not None and isinstance(value_create, self.create_class):
            value = self.create_to_record(value_create)
        else:
            value = self.record_adapter.validate_python(value_create)
        if not self.check_parent_ids(value):
            raise ValueError("Parent IDs do not match")
        await self.storage.create(value)
        return value

    async def update(self, record_id: UUID, value_update: U | dict[str, Any]) -> R:
        if isinstance(value_update, BaseModel):
            dict_patch = value_update.model_dump(exclude_unset=True)
        else:
            dict_patch = copy(value_update)
        if dict_patch == {}:
            raise ValueError("Update patch cannot be empty")
        dict_patch["updated_at"] = datetime.now(UTC)
        if self.parent_ids:
            await self.get(record_id)   # Check if record exists and parent IDs match
        return await self.storage.patch(record_id, dict_patch)

    async def get(self, record_id: UUID) -> R:
        ret = await self.storage.get(record_id)
        if not self.check_parent_ids(ret):
            raise KeyNotExistsException(f"Record {record_id} does not exist")
        return ret

    async def delete(self, record_id: UUID) -> None:
        if self.parent_ids:
            await self.get(record_id)   # Check if record exists and parent IDs match
        await self.storage.delete(record_id)
