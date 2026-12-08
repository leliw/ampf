from typing import override

from pydantic import BaseModel

from .task_registry import TaskRegistry
from .task_runner_model import TaskRunner


class DirectRunner(TaskRunner):
    @override
    def run(self, name: str, payload: BaseModel):
        TaskRegistry.run_task(self, name, payload)

    @override
    async def run_async(self, name: str, payload: BaseModel):
        await TaskRegistry.run_task_async(self, name, payload)

    @classmethod
    def create(cls) -> "DirectRunner":
        return cls()
