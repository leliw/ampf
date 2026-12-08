from typing import Annotated, Literal

import pytest
from pydantic import BaseModel, Field, TypeAdapter

from ampf.base.base_async_collection_storage import BaseAsyncCollectionStorage
from ampf.base.collection_def import CollectionDef
from ampf.in_memory.in_memory_async_factory import InMemoryAsyncFactory
from ampf.tasks.base_task_model import BaseTask, TaskCreate, TaskHeader, TaskStatus, TaskUpdate
from ampf.tasks.base_task_service import BaseTaskService


class T1(BaseTask):
    type: Literal["T1"] = "T1"
    value1: int = 1


class T2(BaseTask):
    type: Literal["T2"] = "T2"
    value2: int = 2


class T2Result(BaseModel):
    # type: Literal["T2"] = "T2"
    value2: int


Task = Annotated[T1 | T2, Field(discriminator="type")]


class TaskService(BaseTaskService[Task, TaskHeader, TaskCreate, TaskUpdate]):
    def __init__(self, storage: BaseAsyncCollectionStorage[Task]) -> None:
        super().__init__(storage, TypeAdapter(Task))


@pytest.fixture
def service() -> TaskService:
    return TaskService(InMemoryAsyncFactory(collection_defs=[CollectionDef("tasks", Task, "id")]).get_collection(Task))


async def test_get_rows(service: TaskService):
    # Given: Task service with empty storage
    # When: Get rows
    ret = [r async for r in service.get_rows()]
    # Then: Empty list is returned
    assert len(ret) == 0


async def test_schedule_get(service: TaskService):
    # Given: Task service with empty storage
    # When: Schedule a new task
    scheduled = await service.schedule(T1(title="1"))
    # Then: Task is returned
    assert scheduled.title == "1"
    assert scheduled.scheduled_at
    assert scheduled.status == TaskStatus.PENDING
    # And: Can be got by id
    got = await service.get(scheduled.id)
    assert got.title == "1"


async def test_start_get_rows(service: TaskService):
    # Given: Task service with a scheduled task
    value = T2(title="2")
    scheduled = await service.schedule(value)
    # When: Start the task
    updated = await service.start(scheduled)
    # Then: Record is returned
    assert updated.title == "2"
    assert updated.started_at
    assert scheduled.status == TaskStatus.RUNNING
    # And: It is in list
    ret = [r async for r in service.get_rows()]
    assert ret[0].title == "2"


async def test_finish_get_rows(service: TaskService):
    # Given: Task service with a started task
    value = T2(title="2")
    scheduled = await service.schedule(value)
    started = await service.start(scheduled)
    # When: Finish the task with result
    finished = await service.finish(started, result=T2Result(value2=200))
    # Then: Record is returned
    assert finished.title == "2"
    assert isinstance(finished, T2)
    assert finished.value2 == 200
    assert finished.finished_at
    assert scheduled.status == TaskStatus.COMPLETED
    # And: It is in list
    ret = [r async for r in service.get_rows()]
    assert ret[0].title == "2"
