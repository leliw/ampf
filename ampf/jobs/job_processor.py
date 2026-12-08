from abc import ABC, abstractmethod
from collections.abc import Awaitable, Callable
from typing import Self

from ampf.base import BaseAsyncCollectionStorage
from ampf.tasks import TaskRunner, TaskStatus
from ampf.tasks.base_task_model import BaseTask, TaskPatch

from .job_model import BaseJobCtx


class BaseJobProcessor[T: BaseJobCtx](ABC):
    def __init__(self, steps: dict[str, Callable[[T], Awaitable[T]]]) -> None:
        self.steps = steps

    @classmethod
    @abstractmethod
    async def create(cls, ctx: T) -> Self: ...

    @abstractmethod
    def get_storage(self) -> BaseAsyncCollectionStorage[T]: ...

    @classmethod
    async def start(cls, task_runner: TaskRunner, ctx: T) -> T:
        ctx.schedule()
        processor = await cls.create(ctx)
        return await processor._start(task_runner, ctx)

    async def _start(self, task_runner: TaskRunner, ctx: T) -> T:
        for step in self.steps:
            ctx.add_task(step)
        for task in ctx.tasks:
            if isinstance(task, BaseTask):
                await self.update_task_status(ctx, task, task.schedule())
            else:
                raise TypeError(f"Unsupported task item type: {type(task)}")
        await self.get_storage().create(ctx)
        await task_runner.run_async(ctx.type, ctx)
        return ctx

    @classmethod
    async def process(cls, ctx: T) -> T:
        processor = await cls.create(ctx)
        return await processor._process(ctx)

    async def _process(self, ctx: T) -> T:
        storage = self.get_storage()
        if ctx.is_finished():
            return ctx
        try:
            task_patch = ctx.start()
            await storage.patch(ctx.id, task_patch)
            while not ctx.is_finished():
                ctx = await self.execute_next_step(ctx)
                await storage.save(ctx)
                # if self.should_checkpoint(ctx):
                #     await self.task_runner.run_async(ctx.type, ctx)
                #     return ctx
            task_patch = ctx.finish()
            await storage.patch(ctx.id, task_patch)
            return ctx
        except Exception as e:
            task_patch = ctx.finish(str(e))
            await storage.patch(ctx.id, task_patch)
            raise

    async def execute_next_step(self, ctx: T) -> T:
        for task in ctx.tasks:
            if isinstance(task, BaseTask) and task.status == TaskStatus.PENDING:
                step_fn = self.steps[task.type]
                await self.update_task_status(ctx, task, task.start())
                try:
                    ret = await step_fn(ctx)
                    await self.update_task_status(ctx, task, task.finish())
                    return ret
                except Exception as e:
                    await self.update_task_status(ctx, task, task.finish(str(e)))
                    raise
        raise RuntimeError("No pending task found to execute")

    async def update_task_status(self, ctx: T, task: BaseTask, task_patch: TaskPatch) -> None:
        """Hook called after a task status change.

        The default implementation does nothing. Subclasses can override this
        method to persist the status change, for example in a data store.

        Args:
            ctx: The context of the processed job.
            task: The task whose status has changed.
            task_patch: The task status and related timestamp updates.
        """
