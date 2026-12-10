from sqlalchemy.ext.asyncio import AsyncSession
from fastapi_pagination import Page
from fastapi_pagination.ext.sqlalchemy import apaginate
from schemas.audit_logs import AuditlogsResponse
from models.audit_logs import AuditLogsModel
from sqlalchemy import select
from datetime import datetime, timezone
from core.uow import UnitOfWork


class AuditRepository:
    def __init__(self, session: AsyncSession):
        self.session = session


    async def get_logs(self, project_id: int) -> Page[AuditlogsResponse]:
        """Возвращаем все логи проекта."""
        query = select(AuditLogsModel).where(
            AuditLogsModel.project_id == project_id).order_by(
                AuditLogsModel.create_date.desc(), AuditLogsModel.id.desc())
        return await apaginate(self.session, query)


    async def add_log(self, 
                      uow: UnitOfWork,
                      project_id: int, 
                      action: str, 
                      performer_name: str, 
                      essence: str,
                      old_value: str | None = None,
                      new_value: str | None = None,
                      assignee_id: int | None = None) -> AuditLogsModel:
        """Создаем лог в проекте."""
        if assignee_id is not None:
            assignee = await uow.user.get_by_id(assignee_id)
            assignee_name = assignee.username
        else:
            assignee_name = None
        audit = AuditLogsModel(action=action,
                               performer_name=performer_name,
                               assignee_name=assignee_name,
                               essence=essence,
                               create_date=datetime.now(timezone.utc).replace(tzinfo=None),
                               project_id=project_id,
                               old_value=old_value,
                               new_value=new_value)
        await self.session.add(audit)
        await self.session.flush()
        return audit
