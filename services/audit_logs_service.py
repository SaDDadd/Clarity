from core.uow import UnitOfWork
from fastapi_pagination import Page
from schemas.audit_logs import AuditlogsResponse
from core.exceptions import NotFoundException


async def get_audit_logs(uow: UnitOfWork, project_id: int) -> Page[AuditlogsResponse]:
    """Возращает список всех логов проекта."""
    if await uow.project.get_project_by_id(project_id) is None:
        raise NotFoundException('Данный проект не найден!')
    return await uow.audit.get_logs(project_id)
