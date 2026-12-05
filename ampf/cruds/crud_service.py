from collections.abc import Awaitable
from copy import copy
from datetime import UTC, datetime
from inspect import isawaitable
from typing import Any
from uuid import UUID

from pydantic import BaseModel, TypeAdapter

from ampf.base.base_async_collection_storage import BaseAsyncCollectionStorage
from ampf.cruds.read_service import ReadService


class CRUDService[R: BaseModel, H: BaseModel, C: BaseModel, U: BaseModel](ReadService[R, H]):
    def __init__(
        self,
        storage: BaseAsyncCollectionStorage[R],
        record_class: type[R] | TypeAdapter[R],
        header_class: type[H],
        create_class: type[C] | None = None,
        update_class: type[U] | None = None,
        parent_ids: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(storage, record_class, header_class, parent_ids)
        self.create_class = create_class
        self.update_class = update_class

    def create_to_record(self, value_create: C) -> R | Awaitable[R]:
        if self.parent_ids:
            value_dict = {**value_create.model_dump(), **self.parent_ids}
        else:
            value_dict = value_create.model_dump()
        return self.record_adapter.validate_python(value_dict, extra="forbid")

    async def create(self, value_create: C | R) -> R:
        if self.create_class is not None and isinstance(value_create, self.create_class):
            value = self.create_to_record(value_create)
        else:
            value = self.record_adapter.validate_python(value_create)
        if isawaitable(value):
            value = await value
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
            await self.get(record_id)  # Check if record exists and parent IDs match
        return await self.storage.patch(record_id, dict_patch)

    async def delete(self, record_id: UUID) -> None:
        if self.parent_ids:
            await self.get(record_id)  # Check if record exists and parent IDs match
        await self.storage.delete(record_id)
