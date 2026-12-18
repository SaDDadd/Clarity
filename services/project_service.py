from core.exceptions import (ConflictException,
                             NotFoundException, PermissionDeniedException)
from schemas.project import (ProjectCreate, ProjectMemberCheck, 
                             ProjectUpdate, UserProjectResponse)
from schemas.project import ProjectMembers
from core.uow import UnitOfWork
from schemas.common import AuditAction, Essense
from cache.cache_keys import (project_key, project_tasks_key, TTL_PROJECT, 
                              project_all_pattern, user_projects_pattern, 
                              user_invitations_pattern, project_task_items_pattern,
                              project_invitations_pattern, user_invitations_key, 
                              user_tasks_pattern)
from cache.cache_service import get_cache, set_cache, delete_cache, delete_cache_by_pattern
from core.filters import ProjectFilter, UserFilter
from fastapi_pagination import Page, Params
from models.user import UserModel


async def update_project(uow: UnitOfWork, project_id: int, project_data: ProjectUpdate, 
                         current_user: UserModel) -> dict:
    """Обновление проекта."""
    project = await uow.project.get_project_by_id(project_id)
    if not project:
        raise NotFoundException('Проект не найден!')
    if not await uow.project.is_user_admin_or_curator(project_id, current_user.user_id):
        raise PermissionDeniedException('Только администратор или куратор могут изменять проект!')
    update_data = project_data.model_dump(exclude_unset=True)
    changes: dict = {}
    if 'project_name' in update_data and update_data['project_name'] != project.project_name:
        changes['project_name'] = update_data['project_name']
    if 'project_description' in update_data and update_data['project_description'] != project.project_description:
        changes['project_description'] = update_data['project_description']
    if not changes:
        return {'message': 'Ничего не изменилось!'}
    project_info = await uow.project.get_project_all_info(project_id)
    member_ids = [i.user_id for i in project_info['members']]
    pending_invitations = await uow.invitation.get_invitation_for_project(project_id)
    invitee_ids = {inv.invitee_id for inv, _ in pending_invitations}
    if 'project_name' in changes:
        await uow.audit.add_log( project_id=project_id, 
                                action=AuditAction.CHANGES, 
                                performer_name=current_user.username,
                                essence=Essense.PROJECT,
                                old_value=project.project_name,
                                new_value=changes['project_name'])
        await uow.project.update_project_name(changes['project_name'], project_id)
    if 'project_description' in changes:
        await uow.audit.add_log(project_id=project_id, 
                                action=AuditAction.CHANGES, 
                                performer_name=current_user.username,
                                essence=Essense.PROJECT,
                                old_value=project.project_description,
                                new_value=changes['project_description'])
        await uow.project.update_project_description(changes['project_description'], project_id)
    await delete_cache(project_key(project_id))
    await delete_cache_by_pattern(project_invitations_pattern(project_id))
    for invitee_id in invitee_ids:
        """Инвалидируем кэш приглашений для приглашённых."""
        await delete_cache_by_pattern(user_invitations_pattern(invitee_id))
    for member_id in member_ids:
        """Инвалидируем кэш проектов для участников."""
        await delete_cache_by_pattern(user_projects_pattern(member_id))
    return {'message': 'Проект обновлен!'}


async def get_admin_projects(uow: UnitOfWork, admin_id: int, project_filter: ProjectFilter | None = None, 
                             params: Params | None = None) -> Page[UserProjectResponse]:
    """Проекты, где пользователь admin."""
    projects = await uow.project.get_projects_by_creator_pagination(admin_id, project_filter, params)
    result: list[UserProjectResponse] = []
    for project in projects.items:
        """Формируем список проектов с ролями."""
        role = await uow.project.get_user_role_in_project(project.project_id, admin_id)
        result.append(UserProjectResponse(
            project_id=project.project_id,
            project_name=project.project_name,
            project_description=project.project_description or '',
            admin_id=project.admin_id,
            role=role
        ))
    return Page[UserProjectResponse](
        items=result,
        total=projects.total,
        page=projects.page,
        size=projects.size,
        pages=projects.pages
    )


async def checking_rights_project(uow: UnitOfWork, project_data: ProjectMemberCheck) -> str:
    """Проверка прав проекта."""
    result = await uow.project.get_user_role_in_project(project_data.project_id, project_data.user_id)
    if result is None:
        raise NotFoundException('Пользователь не состоит в проекте!')
    return result


async def get_project_info(uow: UnitOfWork, project_id: int, user_id: int) -> dict:
    """Получить всю информацию о проекте."""
    project = await uow.project.get_project_by_id(project_id)
    if not project:
        raise NotFoundException('Проект не найден!')
    if not await uow.project.is_user_in_project(project_id, user_id):
        raise PermissionDeniedException('Пользователь не является участником проекта!')
    user_role = await uow.project.get_user_role_in_project(project_id, user_id)
    key = project_key(project_id)
    cached = await get_cache(key)
    if cached is not None:
        """Если данные в кэше, добавляем роль."""
        cached = dict(cached)
        cached['role'] = user_role
        return cached
    project_info = await uow.project.get_project_all_info(project_id)
    info = project_info['project']
    members = project_info['members']
    cache_payload = {
        'project_id': info.project_id,
        'project_name': info.project_name,
        'project_description': info.project_description,
        'admin_id': info.admin_id,
        'members': [
            {
                'user_id': m.user_id,
                'role': m.role_project,
                'username': m.username,
                'joined_date': m.joined_date.isoformat() if m.joined_date else None
            }
            for m in members
        ]
    }
    await set_cache(key, cache_payload, TTL_PROJECT)
    return {**cache_payload, 'role': user_role}


async def get_user_projects(uow: UnitOfWork, current_user_id: int, 
                            project_filter: ProjectFilter | None = None, 
                            params: Params | None = None) -> Page[UserProjectResponse]:
    """Получить проекты пользователя."""
    projects = await uow.project.get_user_projects_pagination(current_user_id, project_filter, params)
    result = []
    for project in projects.items:
        """Формируем список проектов с ролями."""
        role = await uow.project.get_user_role_in_project(project.project_id, current_user_id)
        if role is None:
            role = 'member'
        info = await uow.project.get_project_all_info(project.project_id)
        member_ids = [m.user_id for m in info['members'] if m.user_id != project.admin_id]
        result.append(UserProjectResponse(
            project_id=project.project_id,
            project_name=project.project_name,
            project_description=project.project_description or '',
            admin_id=project.admin_id,
            member_ids=member_ids,
            role=role
        ))
    return Page[UserProjectResponse](
        items=result,
        total=projects.total,
        page=projects.page,
        size=projects.size,
        pages=projects.pages
    )


async def get_project_members(uow: UnitOfWork, project_id: int, user_id: int, 
                              user_filter: UserFilter | None = None, 
                              params: Params | None = None) -> Page[ProjectMembers]:
    """Получение пользователей проекта."""
    if await uow.project.get_project_by_id(project_id) is None:
        raise NotFoundException('Проект не найден!')
    if not await uow.project.is_user_in_project(project_id, user_id):
        raise PermissionDeniedException('Пользователь не состоит в проекте!')
    return await uow.project.get_all_project_participants(project_id, user_filter, params)


async def create_project(uow: UnitOfWork, project_data: ProjectCreate, admin: UserModel) -> dict:
    """Создание проекта."""
    result = await uow.project.create_project_with_admin(
        project_data.project_name,
        project_data.project_description, admin.user_id
    )
    await uow.audit.add_log(project_id=result.project_id, 
                                    action=AuditAction.CREATE, 
                                    performer_name=admin.username,
                                    essence=Essense.PROJECT)
    await delete_cache_by_pattern(user_projects_pattern(admin.user_id))
    return {
        'project_id': result.project_id,
        'project_name': result.project_name,
        'project_description': result.project_description,
        'admin_id': result.admin_id,
    }


async def add_user(uow: UnitOfWork, project_id: int, user_id_to_add: int, current_user: UserModel) -> dict:
    """Добавить пользователя в проект."""
    project = await uow.project.get_project_by_id(project_id)
    if not project:
        raise NotFoundException('Проект не найден!')
    if not await uow.project.is_user_admin_or_curator(project_id, current_user.user_id):
        raise PermissionDeniedException('Только админ и куратор могут добавлять участников!')
    if await uow.invitation.get_pending_invitation(project_id, user_id_to_add):
        """Проверяем наличие активного приглашения."""
        pending = await uow.invitation.get_invitation_for_project(project_id)
        for inv, _ in pending:
            """Ищем приглашение для этого пользователя."""
            if inv.invitee_id == user_id_to_add:
                await uow.invitation.delete_invitation(inv.invitation_id)
                break
    await uow.project.add_user(project_id, user_id_to_add)
    await uow.audit.add_log(project_id=project_id, 
                                action=AuditAction.ADD, 
                                performer_name=current_user.username,
                                assignee_id=user_id_to_add,
                                essence=Essense.USER)
    await delete_cache(project_key(project_id))
    await delete_cache(user_invitations_key(user_id_to_add, 'all'))
    await delete_cache_by_pattern(user_projects_pattern(user_id_to_add))
    return {'message': 'Пользователь добавлен в проект!'}


async def delete_project(uow: UnitOfWork, project_id: int, current_user: UserModel) -> dict:
    """Удаление проекта."""
    project = await uow.project.get_project_by_id(project_id)
    if not project:
        raise NotFoundException('Проект не найден!')
    if not await uow.project.is_user_admin(project_id, current_user.user_id):
        raise PermissionDeniedException('Только администратор может удалить проект!')
    project_info = await uow.project.get_project_all_info(project_id)
    member_ids = [i.user_id for i in project_info['members']]
    pending_invitations = await uow.invitation.get_invitation_for_project(project_id)
    invitee_ids = list({inv.invitee_id for inv, _ in pending_invitations})
    await uow.project.delete_project(project_id)
    """Автоматический каскад по проекту: детали, tasks, task items, comments, invitations."""
    await delete_cache(project_key(project_id))
    await delete_cache_by_pattern(project_all_pattern(project_id))
    for i in member_ids:
        """Инвалидируем кэш проектов."""
        await delete_cache_by_pattern(user_projects_pattern(i))
    for iid in invitee_ids:
        """Инвалидируем кэш проектов."""
        await delete_cache_by_pattern(user_invitations_pattern(iid))
    return {'message': 'Проект успешно удален!'}


async def delete_project_user(uow: UnitOfWork, project_id: int, user_id_to_del: int, 
                              current_user: UserModel) -> dict:
    """Удаляет участника из проекта."""
    if await uow.project.get_project_by_id(project_id) is None:
        raise NotFoundException('Проект не найден!')
    if not await uow.user.check_user_exists(user_id_to_del):
        raise NotFoundException('Нельзя удалить пользователя: его не существует!')
    if not await uow.project.is_user_in_project(project_id, user_id_to_del):
        raise ConflictException('Пользователь не состоит в проекте!')
    if not await uow.project.is_user_admin_or_curator(project_id, current_user.user_id):
        raise PermissionDeniedException('Только админ и куратор могут удалить пользователя!')
    await uow.project.unassign_user_tasks_in_project(project_id, user_id_to_del)
    await uow.audit.add_log(project_id=project_id, 
                            action=AuditAction.DELETE, 
                            performer_name=current_user,
                            assignee_id=user_id_to_del,
                            essence=Essense.USER)
    await uow.project.delete_user_from_project(project_id, user_id_to_del)
    await delete_cache(project_key(project_id))
    await delete_cache(project_tasks_key(project_id))
    await delete_cache_by_pattern(user_tasks_pattern(user_id_to_del))
    await delete_cache_by_pattern(project_task_items_pattern(project_id))
    await delete_cache_by_pattern(user_projects_pattern(user_id_to_del))
    return {'message': 'Пользователь удален из проекта!'}


async def leave_from_project(uow: UnitOfWork, project_id: int, current_user: UserModel) -> dict:
    """Выйти из проекта."""
    if await uow.project.get_project_by_id(project_id) is None:
        raise NotFoundException('Проект не найден!')
    if not await uow.project.is_user_in_project(project_id, current_user.user_id):
        raise ConflictException('Пользователь не состоит в проекте!')
    project_info = await uow.project.get_project_all_info(project_id)
    member_ids = [i.user_id for i in project_info['members']]
    is_admin = await uow.project.is_user_admin(project_id, current_user.user_id)
    new_admin_id = None
    invitee_ids: list[int] = []
    if is_admin:
        """Назначаем нового администратора или удаляем проект."""
        new_admin_id = await uow.project.automatically_assign_admin(project_id, current_user.user_id)
        if new_admin_id is None:
            """Если участников не осталось, удаляем проект."""
            pending = await uow.invitation.get_invitation_for_project(project_id)
            invitee_ids = list({inv.invitee_id for inv, _ in pending})
            await uow.project.delete_project(project_id)
        else:
            """Снимаем задачи и удаляем администратора из проекта."""
            await uow.project.unassign_user_tasks_in_project(project_id, current_user.user_id)
            await uow.audit.add_log(project_id=project_id, 
                                            action=AuditAction.EXIT, 
                                            performer_name=current_user.username,
                                            essence=Essense.USER, 
                                            assignee_id=new_admin_id)
            await uow.project.delete_user_from_project(project_id, current_user.user_id)
    else:
        """Снимаем задачи и удаляем участника из проекта."""
        await uow.project.unassign_user_tasks_in_project(project_id, current_user.user_id)
        await uow.audit.add_log(project_id=project_id, 
                                action=AuditAction.EXIT, 
                                performer_name=current_user.username,
                                essence=Essense.USER)
        await uow.project.delete_user_from_project(project_id, current_user.user_id)
    if is_admin and new_admin_id is None:
        """Проект удалён — автоматический каскад по всем ключам проекта."""
        await delete_cache(project_key(project_id))
        await delete_cache_by_pattern(project_all_pattern(project_id))
    else:
        await delete_cache(project_key(project_id))
        await delete_cache(project_tasks_key(project_id))
        await delete_cache_by_pattern(project_task_items_pattern(project_id))
    for member_id in member_ids:
        """Инвалидируем кэш для каждого участника."""
        if member_id == current_user.user_id:
            """Пропускаем текущего пользователя."""
            continue
        await delete_cache_by_pattern(user_projects_pattern(member_id))
    for iid in invitee_ids:
        """Инвалидируем кэш приглашений для приглашённых."""
        await delete_cache_by_pattern(user_invitations_pattern(iid))
    return {'message': 'Вы вышли из проекта!'}