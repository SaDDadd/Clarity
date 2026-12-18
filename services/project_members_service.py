from core.exceptions import NotFoundException, PermissionDeniedException
from core.uow import UnitOfWork
from cache.cache_keys import project_key, user_projects_pattern
from cache.cache_service import delete_cache, delete_cache_by_pattern
from schemas.common import AuditAction, Essense, ProjectRole
from models.user import UserModel


async def update_member_role(uow: UnitOfWork, user_id: int, project_id: int, 
                             role_project: str, current_user: UserModel) -> dict:
    """Обновление роли участника."""
    project = await uow.project.get_project_by_id(project_id)
    if not project:
        raise NotFoundException('Проект не найден!')
    if not await uow.project.is_user_admin_or_curator(project_id, current_user.user_id):
        raise PermissionDeniedException('Только админ и куратор могут обновлять роль!')
    if not await uow.project.is_user_in_project(project_id, user_id):
        raise NotFoundException('Пользователь не состоит в проекте!')
    current_role = await uow.project.get_user_role_in_project(project_id, user_id)
    if current_role == role_project:
        return {'message': 'Роль уже установлена!'}
    await uow.project.update_user_role(project_id, user_id, role_project)
    await uow.audit.add_log(project_id=project_id, 
                            action=AuditAction.CHANGES, 
                            performer_name=current_user.username,
                            assignee_id=user_id,
                            old_value=current_role,
                            new_value=role_project,
                            essence=Essense.USER)
    await delete_cache(project_key(project_id))
    project_info = await uow.project.get_project_all_info(project_id)
    for member in project_info['members']:
        """Инвалидируем кэш проектов для каждого участника."""
        await delete_cache_by_pattern(user_projects_pattern(member.user_id))
    return {'message': 'Роль обновлена!'}


async def transfer_admin(uow: UnitOfWork, project_id: int, new_admin_id: int, 
                         current_user: UserModel) -> dict:
    """Передача админа: старый админ становится куратором."""
    project = await uow.project.get_project_by_id(project_id)
    if not project:
        raise NotFoundException('Проект не найден!')
    if not await uow.project.is_user_admin(project_id, current_user.user_id):
        raise PermissionDeniedException('Только админ может передать роль админа!')
    if not await uow.project.is_user_in_project(project_id, new_admin_id):
        raise NotFoundException('Новый администратор не состоит в проекте!')
    await uow.project.reassign_admin(project_id, new_admin_id)
    await delete_cache(project_key(project_id))
    project_info = await uow.project.get_project_all_info(project_id)
    await uow.audit.add_log(project_id=project_id, 
                           action=AuditAction.CHANGES, 
                           performer_name=current_user.username,
                           assignee_id=new_admin_id,
                           old_value=(ProjectRole.CURATOR).value,
                           new_value=(ProjectRole.ADMIN).value,
                           essence=Essense.USER)
    for member in project_info['members']:
        """Инвалидируем кэш проектов для каждого участника."""
        await delete_cache_by_pattern(user_projects_pattern(member.user_id))
    return {'message': 'Роль администратора передана! Старый администратор стал куратором.'}