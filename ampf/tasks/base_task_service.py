from pydantic import BaseModel, TypeAdapter

from ampf.base import BaseAsyncCollectionStorage
from ampf.cruds import CRUDService

from .base_task_model import BaseTask, TaskCreate, TaskHeader, TaskUpdate


class BaseTaskService[R: BaseTask, H: BaseModel, C: BaseModel, U: TaskUpdate](CRUDService[R, H, C, U | TaskUpdate]):
    def __init__(
        self,
        storage: BaseAsyncCollectionStorage[R],
        record_class: type[R] | TypeAdapter[R],
        header_class: type[H] = TaskHeader,
        create_class: type[C] = TaskCreate,
        update_class: type[U] = TaskUpdate,
    ) -> None:
        super().__init__(storage, record_class, header_class, create_class, update_class)

    async def schedule(self, task: R) -> R:
        task.schedule()
        await self.create(task)
        return task

    async def start(self, task: R) -> R:
        await self.update(task.id, task.start())
        return task

    async def finish(self, task: R, error_message: str | None = None, result: BaseModel | None = None) -> R:
        status_patch = task.finish(error_message)

        if result is not None:
            result_patch = result.model_dump(exclude_unset=True)
            result_patch.update(status_patch.model_dump(exclude_unset=True))
            status_patch = result_patch

        return await self.update(task.id, status_patch)
