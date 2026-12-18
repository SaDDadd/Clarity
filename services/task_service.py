from core.exceptions import (NotFoundException,
    PermissionDeniedException, LackOfInformationException)
from schemas.task import TaskResponse, TaskCreate, TaskUpdate
from schemas.common import TaskStatus
from core.uow import UnitOfWork
from cache.cache_keys import (task_key, TTL_TASK, project_tasks_key, user_tasks_pattern, 
                              task_comments_list_key)
from cache.cache_service import get_cache, delete_cache, set_cache, delete_cache_by_pattern
from core.filters import TaskFilter
from fastapi_pagination import Page, Params
from schemas.common import AuditAction, Essense
from models.user import UserModel
import json


async def _serialize_tasks(uow: UnitOfWork, user_id: int, tasks) -> list[dict]:
    """Сериализует задачи с флагом is_favorite и списком исполнителей."""
    task_ids = [t.task_id for t in tasks]
    fav_ids = await uow.task.get_favorite_task_ids(user_id, task_ids)
    performer_map = await uow.task.get_performer_ids(task_ids)
    items: list[dict] = []
    for t in tasks:
        item = TaskResponse.model_validate(t).model_dump(mode='json')
        item['is_favorite'] = t.task_id in fav_ids
        item['assigned_to'] = performer_map.get(t.task_id, [])
        items.append(item)
    return items


async def update_task(uow: UnitOfWork, project_id: int, task_id: int, current_user: UserModel,
                      task: TaskUpdate) -> dict:
    """Обновляет задачу."""
    update_data = task.model_dump(exclude_unset=True)
    if 'task_status' in update_data:
        update_data['task_status'] = task.task_status.value
    if 'task_priority' in update_data:
        update_data['task_priority'] = task.task_priority.value
    if not update_data:
        return {'message': 'Нет данных для обновления!'}
    if 'title' in update_data and update_data['title'] is None:
        raise LackOfInformationException('Название задачи не может быть пустым!')
    if not await uow.task.is_task_in_project(project_id, task_id):
        raise NotFoundException('Задачи нет в проекте!')
    if not await uow.project.is_user_in_project(project_id, current_user.user_id):
        raise PermissionDeniedException('Текущего пользователя нет в проекте!')
    if update_data.get('assigned_to') is not None:
        for uid in set(update_data['assigned_to']):
            if not await uow.user.check_user_exists(uid):
                raise NotFoundException('Такого пользователя не существует!')
    old_task = await uow.task.get_task_by_id(task_id)
    old_performers = set((await uow.task.get_performer_ids([task_id])).get(task_id, []))
    new_performers = (
        set(update_data['assigned_to'])
        if 'assigned_to' in update_data and update_data['assigned_to'] is not None
        else old_performers
    )
    old_data = TaskResponse.model_validate(old_task).model_dump(mode='json')
    old_data['assigned_to'] = sorted(old_performers)
    old_value = json.dumps(old_data, ensure_ascii=False)
    audit_new_value = json.dumps(update_data, default=str)
    await uow.task.update_task_by_id(project_id, task_id, update_data)
    await uow.audit.add_log(
        project_id=project_id,
        action=AuditAction.CHANGES,
        performer_name=current_user.username,
        essence=Essense.TASK,
        assignee_id=next(iter(new_performers), None),
        old_value=old_value,
        new_value=audit_new_value
    )
    await delete_cache(task_key(project_id, task_id))
    await delete_cache(project_tasks_key(project_id))
    for uid in old_performers | new_performers | {current_user.user_id}:
        await delete_cache_by_pattern(user_tasks_pattern(uid))
    return {'message': 'Задача обновилась!'}


async def get_project_tasks(uow: UnitOfWork, project_id: int, current_user_id: int,
                            task_filter: TaskFilter | None = None,
                            params: Params | None = None) -> Page[TaskResponse]:
    """Возвращает все задачи проекта."""
    if await uow.project.get_project_by_id(project_id) is None:
        raise NotFoundException('Данного проекта не существует!')
    if not await uow.project.is_user_in_project(project_id, current_user_id):
        raise PermissionDeniedException('Пользователя нет в проекте!')
    data = await uow.task.get_project_tasks(project_id, task_filter, params)
    items = await _serialize_tasks(uow, current_user_id, data.items)
    return Page[TaskResponse](
        items=items, 
        total=data.total, 
        page=data.page, 
        size=data.size, 
        pages=data.pages
    )


async def get_all_user_tasks(uow: UnitOfWork, current_user_id: int,
                             task_filter: TaskFilter | None = None,
                             params: Params | None = None) -> Page[TaskResponse]:
    """Получить все задачи пользователя."""
    data = await uow.task.get_all_tasks_for_user(current_user_id, task_filter, params)
    items = await _serialize_tasks(uow, current_user_id, data.items)
    return Page[TaskResponse](
        items=items, 
        total=data.total, 
        page=data.page, 
        size=data.size, 
        pages=data.pages
    )


async def get_favorite_tasks(uow: UnitOfWork, current_user_id: int, 
                             task_filter: TaskFilter | None = None,
                             params: Params | None = None) -> Page[TaskResponse]:
    """Получить избранные задачи пользователя."""
    data = await uow.task.get_favorite_tasks_for_user(current_user_id, task_filter, params)
    items = await _serialize_tasks(uow, current_user_id, data.items)
    return Page[TaskResponse](
        items=items,
        total=data.total,
        page=data.page,
        size=data.size,
        pages=data.pages
    )


async def get_task_info(uow: UnitOfWork, project_id: int, current_user_id: int,
                        task_id: int) -> dict:
    """Возвращает информацию о задаче."""
    if await uow.project.get_project_by_id(project_id) is None:
        raise NotFoundException('Данного проекта не существует!')
    if not await uow.project.is_user_in_project(project_id, current_user_id):
        raise PermissionDeniedException('Текущего пользователя нет в проекте!')
    if not await uow.task.is_task_in_project(project_id, task_id):
        raise NotFoundException('Задачи нет в проекте!')
    key = task_key(project_id, task_id)
    cached = await get_cache(key)
    if cached is not None:
        data = dict(cached)
    else:
        task = await uow.task.get_task_by_id(task_id)
        if task is None:
            raise NotFoundException('Задачи нет в проекте!')
        data = TaskResponse.model_validate(task).model_dump(mode='json')
        data['assigned_to'] = sorted((await uow.task.get_performer_ids([task_id])).get(task_id, []))
        data['is_favorite'] = False
        await set_cache(key, data, TTL_TASK)
    data['is_favorite'] = await uow.task.is_favorite(current_user_id, project_id, task_id)
    return data


async def get_tasks_user(uow: UnitOfWork, current_user_id: int, 
                         task_filter: TaskFilter | None = None, 
                         params: Params | None = None) -> Page[dict]:
    """Возвращает все задачи, назначенные на пользователя."""
    data = await uow.task.get_tasks_by_user(current_user_id, task_filter, params)
    items = await _serialize_tasks(uow, current_user_id, data.items)
    return Page[TaskResponse](
        items=items,
        total=data.total,
        page=data.page,
        size=data.size,
        pages=data.pages
    )


async def toggle_favorite(uow: UnitOfWork, project_id: int, task_id: int,
                          current_user_id: int) -> dict:
    """Переключает избранное для конкретного пользователя."""
    if await uow.project.get_project_by_id(project_id) is None:
        raise NotFoundException('Данного проекта не существует!')
    if not await uow.project.is_user_in_project(project_id, current_user_id):
        raise PermissionDeniedException('Текущего пользователя нет в проекте!')
    if not await uow.task.is_task_in_project(project_id, task_id):
        raise NotFoundException('Задачи нет в проекте!')
    is_favorite = await uow.task.toggle_favorite(current_user_id, project_id, task_id)
    return {"message": "Избранное обновлено!", "is_favorite": is_favorite}


async def change_status(uow: UnitOfWork, project_id: int, task_id: int, current_user: UserModel,
                        task_status: TaskStatus) -> dict:
    """Изменяет статус задачи."""
    if await uow.project.get_project_by_id(project_id) is None:
        raise NotFoundException('Данного проекта не существует!')
    if not await uow.project.is_user_in_project(project_id, current_user.user_id):
        raise PermissionDeniedException('Текущего пользователя нет в проекте!')
    if not await uow.task.is_task_in_project(project_id, task_id):
        raise NotFoundException('Задачи нет в проекте!')
    task = await uow.task.get_task_by_id(task_id)
    performers = set((await uow.task.get_performer_ids([task_id])).get(task_id, []))
    old_value = task.task_status
    changed = await uow.task.update_task_status(project_id, task_id, task_status.value)
    if not changed:
        return {'message': 'Статус уже установлен!'}
    await uow.audit.add_log(
        project_id=project_id,
        action=AuditAction.CHANGES,
        performer_name=current_user.username,
        essence=Essense.TASK,
        old_value=old_value,
        new_value=task_status.value
    )
    await delete_cache(task_key(project_id, task_id))
    await delete_cache(project_tasks_key(project_id))
    for uid in performers | {current_user.user_id}:
        await delete_cache_by_pattern(user_tasks_pattern(uid))
    return {'message': 'Статус обновлен!'}


async def create_task(uow: UnitOfWork, project_id: int, current_user: UserModel, 
                      task: TaskCreate) -> dict:
    """Создаёт задачу."""
    if await uow.project.get_project_by_id(project_id) is None:
        raise NotFoundException('Данного проекта не существует! ')
    if not await uow.project.is_user_in_project(project_id, current_user.user_id):
        raise PermissionDeniedException('Текущего пользователя нет в проекте!')
    if task.assigned_to:
        for uid in set(task.assigned_to):
            if not await uow.user.check_user_exists(uid):
                raise NotFoundException('Такого пользователя не существует!')
    result = await uow.task.create_task(project_id, task)
    await uow.audit.add_log(
        project_id=project_id,
        action=AuditAction.CREATE,
        performer_name=current_user.username,
        essence=Essense.TASK
    )
    await uow.session.refresh(result)
    await delete_cache(project_tasks_key(project_id))
    for uid in set(task.assigned_to or []):
        await delete_cache_by_pattern(user_tasks_pattern(uid))
    data = TaskResponse.model_validate(result).model_dump(mode='json')
    data['assigned_to'] = sorted(set(task.assigned_to or []))
    return data


async def delete_task(uow: UnitOfWork, project_id: int, task_id: int, current_user: UserModel) -> dict:
    """Удаляет задачу."""
    if await uow.project.get_project_by_id(project_id) is None:
        raise NotFoundException('Данного проекта не существует!')
    if not await uow.project.is_user_in_project(project_id, current_user.user_id):
        raise PermissionDeniedException('Текущего пользователя нет в проекте!')
    if not await uow.task.is_task_in_project(project_id, task_id):
        raise NotFoundException('Задачи нет в проекте!')
    if not await uow.project.is_user_admin_or_curator(project_id, current_user.user_id):
        raise PermissionDeniedException('Только админ и куратор могут удалить задачу!')
    await uow.task.delete_task(task_id)
    await uow.audit.add_log( project_id=project_id, 
                            action=AuditAction.DELETE, 
                            performer_name=current_user.username,
                            essence=Essense.TASK)
    await delete_cache(task_key(project_id, task_id))
    await delete_cache(project_tasks_key(project_id))
    await delete_cache(task_comments_list_key(project_id, task_id))
    return {'message': 'Задача удалена из проекта!'}