from core.uow import UnitOfWork
from fastapi_pagination import Page, Params
from schemas.audit_logs import AuditlogsResponse
from core.filters import AuditLogsFilter
from core.exceptions import NotFoundException, PermissionDeniedException
from models.user import UserModel


async def get_audit_logs(uow: UnitOfWork, project_id: int, current_user: UserModel,
                         log_filter: AuditLogsFilter | None = None,
                         params: Params | None = None) -> Page[AuditlogsResponse]:
    """Возращает список всех логов проекта."""
    if await uow.project.get_project_by_id(project_id) is None:
        raise NotFoundException('Данный проект не найден!')
    if not await uow.project.is_user_in_project(project_id, current_user.user_id):
        raise PermissionDeniedException('Текущего пользователя нет в проекте!')
    result = await uow.audit.get_logs(project_id, log_filter, params)
    items = [AuditlogsResponse.model_validate(x).model_dump(mode='json') for x in result.items]
    return Page[AuditlogsResponse](
        items=items, 
        total=result.total, 
        page=result.page, 
        size=result.size, 
        pages=result.pages
    )