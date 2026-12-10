from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy import ForeignKey, Enum, String, func, Text
from core.database import Base
import datetime

class AuditLogsModel(Base):
    __tablename__ = 'audit_logs'

    id: Mapped[int] = mapped_column(primary_key=True)
    action: Mapped[str] = mapped_column(Enum('changes', 'sent', 'add', 'delete', 'exit', 'create', 'expire'), nullable=False)
    performer_name: Mapped[str] = mapped_column(String(30), nullable=False)
    assignee_name: Mapped[str] = mapped_column(String(30), nullable=True)
    essence: Mapped[str] = mapped_column(Enum('project', 'task', 'user', 'comment'), nullable=False)
    create_date: Mapped[datetime.datetime] = mapped_column(nullable=False, server_default=func.now())
    project_id: Mapped[int] = mapped_column(ForeignKey('projects.project_id', ondelete='CASCADE'))
    old_value: Mapped[str] = mapped_column(Text, nullable=True)
    new_value: Mapped[str] = mapped_column(Text, nullable=True)