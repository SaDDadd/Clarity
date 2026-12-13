from sqlalchemy.ext.asyncio import AsyncSession
from fastapi_pagination import Page, Params
from fastapi_pagination.ext.sqlalchemy import apaginate
from models.audit_logs import AuditLogsModel
from core.filters import AuditLogsFilter
from sqlalchemy import select
from datetime import datetime, timezone
from models.user import UserModel


class AuditRepository():
    def __init__(self, session: AsyncSession):
        self.session = session


    async def get_logs(self, project_id: int, 
                       filter: AuditLogsFilter | None = None, 
                       params: Params | None = None) -> Page[AuditLogsModel]:
        """Возвращаем все логи проекта."""
        query = select(AuditLogsModel).where(
            AuditLogsModel.project_id == project_id).order_by(
                AuditLogsModel.create_date.desc(), AuditLogsModel.id.desc())
        if filter:
            query = filter.filter(query)
        return await apaginate(self.session, query, params=params)


    async def add_log(self, 
                      project_id: int, 
                      action: str, 
                      performer_name: str, 
                      essence: str,
                      old_value: str | None = None,
                      new_value: str | None = None,
                      assignee_id: int | None = None) -> AuditLogsModel:
        """Создаем лог в проекте."""
        if assignee_id is not None:
            assignee = await self.get_by_id(assignee_id)
            assignee_name = assignee.username if assignee else None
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
        self.session.add(audit)
        await self.session.flush()
        return audit


    async def get_by_id(self, user_id: int) -> UserModel:
        """Получить пользователя по id."""
        result = await self.session.execute(select(UserModel).where(
            UserModel.user_id == user_id))
        return result.scalar_one_or_none()