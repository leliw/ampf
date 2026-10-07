from typing import Self, override

import pytest

from ampf.base.base_async_collection_storage import BaseAsyncCollectionStorage
from ampf.base.collection_def import CollectionDef
from ampf.dependency.dependency_registry import DependencyRegistry
from ampf.in_memory.in_memory_async_factory import InMemoryAsyncFactory
from ampf.jobs.job_model import BaseJobCtx
from ampf.jobs.job_processor import BaseJobProcessor
from ampf.tasks.direct_runner import DirectRunner
from ampf.tasks.task_registry import TaskRegistry


@pytest.mark.asyncio
async def test_one_step():
    # Given: A Job context
    class TestJobCtx(BaseJobCtx):
        type: str
        in_str: str
        value: str | None = None

        @classmethod
        def create(cls, type: str, in_str: str) -> Self:
            return cls(type=type, in_str=in_str)

    # And: A registered collection for job context
    InMemoryAsyncFactory(collection_defs=[CollectionDef("jobs", TestJobCtx)])

    # And: A Job processor with one step
    class MasterProfileJobProcessor(BaseJobProcessor[TestJobCtx]):
        def __init__(self) -> None:
            super().__init__(
                {
                    "step_one": self.step_one,
                },
            )

        @override
        @classmethod
        async def create(cls, ctx: TestJobCtx) -> Self:
            return cls()

        @override
        def get_storage(self) -> BaseAsyncCollectionStorage[TestJobCtx]:
            return DependencyRegistry.get(BaseAsyncCollectionStorage[TestJobCtx])

        @staticmethod
        async def step_one(ctx: TestJobCtx) -> TestJobCtx:
            ctx.value = f"Processed: {ctx.in_str}"
            return ctx

    # And: The job processor is registered as a task
    @TaskRegistry.register("test-job")
    async def process(ctx: TestJobCtx) -> None:
        await MasterProfileJobProcessor.process(ctx)

    # When: The job is run
    task_runner = DirectRunner()
    ctx = TestJobCtx.create("test-job", "xxx")
    await MasterProfileJobProcessor.start(task_runner, ctx)

    # Then: The context is changed by the job step
    assert ctx.value == "Processed: xxx"
