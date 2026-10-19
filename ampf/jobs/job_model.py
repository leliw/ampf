from abc import ABC

from pydantic import Field

from ampf.tasks.base_task_model import BaseTask


class BaseJobCtx(BaseTask, ABC):
    tasks: list[BaseTask | set[BaseTask]] = Field(default_factory=list)

    def add_task(self, task_type: str) -> BaseTask:
        task = BaseTask(type=task_type)
        self.tasks.append(task)
        return task

    def is_finished(self, tasks: set[BaseTask] | list[BaseTask | set[BaseTask]] | None = None) -> bool:
        items = self.tasks if tasks is None else tasks
        return all(self.is_finished(item) if isinstance(item, set) else item.is_finished() for item in items)
