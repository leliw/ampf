from datetime import UTC, datetime
from enum import StrEnum
from typing import Protocol, Self
from uuid import UUID, uuid4

from pydantic import BaseModel, Field


class TaskStatus(StrEnum):
    PENDING = "PENDING"
    RUNNING = "RUNNING"
    COMPLETED = "COMPLETED"
    FAILED = "FAILED"
    CANCELED = "CANCELED"

    def is_finished(self) -> bool:
        return self not in {TaskStatus.PENDING, TaskStatus.RUNNING}

class TaskStatusException(Exception): ...

class TaskCreate(BaseModel):
    type: str


class TaskPatch(BaseModel):
    status: TaskStatus | None = None
    error_message: str | None = None
    scheduled_at: datetime | None = None
    started_at: datetime | None = None
    finished_at: datetime | None = None


TaskUpdate = TaskPatch


class TaskFieldsProtocol(Protocol):
    status: TaskStatus | None = None
    error_message: str | None = None
    scheduled_at: datetime | None = None
    started_at: datetime | None = None
    finished_at: datetime | None = None


class TaskMixin:
    def is_finished(self: TaskFieldsProtocol) -> bool:
        return False if not self.status else self.status.is_finished()

    def schedule(self: TaskFieldsProtocol) -> TaskPatch:
        self.scheduled_at = datetime.now(UTC)
        self.status = TaskStatus.PENDING
        return TaskPatch(scheduled_at=self.scheduled_at, status=self.status)

    def start(self: TaskFieldsProtocol) -> TaskPatch:
        self.started_at = datetime.now(UTC)
        self.status = TaskStatus.RUNNING
        return TaskPatch(started_at=self.started_at, status=self.status)

    def finish(self: TaskFieldsProtocol, error_message: str | None = None) -> TaskPatch:
        self.finished_at = datetime.now(UTC)
        self.status = TaskStatus.COMPLETED if error_message is None else TaskStatus.FAILED
        self.error_message = error_message
        return TaskPatch(finished_at=self.finished_at, status=self.status, error_message=self.error_message)


class BaseTask(BaseModel, TaskMixin):
    """Base class for all tasks run in background."""

    id: UUID = Field(default_factory=uuid4)
    type: str
    external: bool = False
    title: str | None = None
    description: str | None = None
    status: TaskStatus | None = None
    error_message: str | None = None
    scheduled_at: datetime | None = None
    started_at: datetime | None = None
    finished_at: datetime | None = None

    def __hash__(self) -> int:
        return hash(self.id)

    def __eq__(self, other: object) -> bool:
        if not isinstance(other, BaseTask):
            return NotImplemented
        return self.id == other.id


class TaskHeader(BaseModel):
    """Default class returning basic information about task."""

    id: UUID
    type: str
    external: bool
    status: TaskStatus | None = None
    error_message: str | None = None
    title: str | None = None
    description: str | None = None
    scheduled_at: datetime | None = None
    started_at: datetime | None = None
    finished_at: datetime | None = None

    @classmethod
    def from_task(cls, task: BaseTask) -> Self:
        return cls(
            id=task.id,
            type=task.type,
            external=task.external,
            title=task.title,
            description=task.description,
            status=task.status,
            error_message=task.error_message,
            scheduled_at=task.scheduled_at,
            started_at=task.started_at,
            finished_at=task.finished_at,
        )
