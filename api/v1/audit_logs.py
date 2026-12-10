from fastapi import APIRouter, Depends
from schemas.audit_logs import AuditlogsResponse
from core.uow import UnitOfWork
from core.dependencies import get_uow
from fastapi_pagination import Page
from services.audit_logs_service import get_audit_logs

router = APIRouter()

@router.get('/projects/{project_id}/audit', response_model=Page[AuditlogsResponse], 
            tags=['Аудит'], summmary='Получить аудит-логи в проекте.')
async def get_audit_logs_endpoint(project_id: int, uow: UnitOfWork = Depends(get_uow)):
    """вывод аудит-лога проекта."""
    return await get_audit_logs(uow, project_id)