from fastapi import APIRouter, Depends
from schemas.audit_logs import AuditlogsResponse
from core.uow import UnitOfWork
from core.dependencies import get_uow
from fastapi_pagination import Page, Params
from fastapi_filter import FilterDepends
from core.filters import AuditLogsFilter
from services.audit_logs_service import get_audit_logs
from core.dependencies import current_user
from models.user import UserModel

router = APIRouter()

@router.get('/projects/{project_id}/audit', response_model=Page[AuditlogsResponse], \
            tags=['Аудит'], summary='Получить аудит-логи в проекте.')
async def get_audit_logs_endpoint(project_id: int, params: Params = Depends(), 
                                  filter: AuditLogsFilter = FilterDepends(AuditLogsFilter), 
                                  current_user: UserModel = Depends(current_user), uow: UnitOfWork = Depends(get_uow)):
    """Вывод аудит-лога проекта."""
    return await get_audit_logs(uow, project_id, current_user, filter, params)