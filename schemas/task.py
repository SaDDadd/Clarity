from pydantic import BaseModel, Field, ConfigDict
import datetime
from schemas.common import TaskStatus, TaskPriority

class TaskBase(BaseModel):
    title: str = Field(min_length=1, max_length=150)
    task_description: str | None = Field(default=None, max_length=1000)
    task_status: TaskStatus = Field(default=TaskStatus.PENDING)
    task_priority: TaskPriority = Field(default=TaskPriority.LOW)
    deadline: datetime.date | None = Field(default=None)

class TaskCreate(TaskBase):
    title: str = Field(min_length=1, max_length=150)
    assigned_to: list[int] | None = None

class TaskUpdate(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=150)
    task_description: str | None = Field(default=None, max_length=1000)
    task_status: TaskStatus | None = None
    task_priority: TaskPriority | None = None
    assigned_to: list[int] | None = None
    deadline: datetime.date | None = None

class TaskStatusUpdate(BaseModel):
    task_status: TaskStatus

class TaskResponse(TaskBase):
    task_id: int
    project_id: int
    assigned_to: list[int] | None = []
    is_favorite: bool = False
    created_date: datetime.datetime
    update_date: datetime.datetime | None = None
    model_config = ConfigDict(from_attributes=True)