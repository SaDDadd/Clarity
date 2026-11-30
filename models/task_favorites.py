from sqlalchemy.orm import Mapped, mapped_column
from core.database import Base
from sqlalchemy import PrimaryKeyConstraint, ForeignKey

class TaskFavoritesModel(Base):
    __tablename__ = 'tasks_favorite'
    __table_args__ = (PrimaryKeyConstraint('user_id', 'task_id', 'project_id'),)

    user_id: Mapped[int] = mapped_column(ForeignKey('users.user_id', ondelete='CASCADE'), nullable=False)
    task_id: Mapped[int] = mapped_column(ForeignKey('tasks.task_id', ondelete='CASCADE'), nullable=False)
    project_id: Mapped[int] = mapped_column(ForeignKey('projects.project_id', ondelete='CASCADE'), nullable=False)