import datetime

from core.exceptions import (InvalidDeadlineException, NotFoundException,
    PermissionDeniedException, LackOfInformationException)
from schemas.task import TaskResponse, TaskCreate, TaskUpdate, FavoriteTasks
from schemas.common import TaskStatus
from core.uow import UnitOfWork
from cache.cache_keys import task_key, TTL_TASK, project_tasks_key, user_tasks_pattern, task_comments_list_key
from cache.cache_service import get_cache, delete_cache, set_cache, delete_cache_by_pattern
from core.filters import TaskFilter
from fastapi_pagination import Page, Params


async def _serialize_tasks(uow: UnitOfWork, user_id: int, tasks) -> list[dict]:
    """Сериализует задачи с флагом is_favorite."""
    task_ids = [t.task_id for t in tasks]
    fav_ids = await uow.task.get_favorite_task_ids(user_id, task_ids)
    items: list[dict] = []
    for t in tasks:
        item = TaskResponse.model_validate(t).model_dump(mode='json')
        item['is_favorite'] = t.task_id in fav_ids
        items.append(item)
    return items


async def update_task(uow: UnitOfWork, project_id: int, task_id: int, current_user_id: int,
                      task: TaskUpdate) -> dict:
    """Обновляет задачу."""
    update_data = task.model_dump(exclude_unset=True)
    if 'task_status' in update_data:
        if update_data['task_status'] is None:
            raise LackOfInformationException('Статус задачи не может быть null!')
        update_data['task_status'] = task.task_status.value
    if 'task_priority' in update_data:
        if update_data['task_priority'] is None:
            raise LackOfInformationException('Приоритет не может быть null!')
        update_data['task_priority'] = task.task_priority.value
    if not update_data:
        return {'message': 'Нет данных для обновления!'}
    if 'title' in update_data and update_data['title'] is None:
        raise LackOfInformationException('Название задачи не может быть пустым!')
    if not await uow.task.is_task_in_project(project_id, task_id):
        raise NotFoundException('Задачи нет в проекте!')
    if not await uow.project.is_user_in_project(project_id, current_user_id):
        raise PermissionDeniedException('Текущего пользователя нет в проекте!')
    is_performer = await uow.task.is_user_task_performer(task_id, current_user_id)
    is_admin_or_curator = await uow.project.is_user_admin_or_curator(project_id, current_user_id)
    if not (is_performer or is_admin_or_curator):
        raise PermissionDeniedException('Задачу могут обновлять только админ, куратор или назначенный исполнитель!')
    if not is_admin_or_curator:
        restricted = {'deadline', 'assigned_to', 'task_priority'} & set(update_data.keys())
        if restricted:
            raise PermissionDeniedException('Только администратор или куратор может менять дедлайн, исполнителя и приоритет задачи!')
    if 'deadline' in update_data and update_data['deadline'] is not None:
        if update_data['deadline'] < datetime.date.today():
            raise InvalidDeadlineException('Время дэдлайна не может быть меньше сегодняшнего дня!')
    if 'assigned_to' in update_data and update_data['assigned_to'] is not None:
        if not await uow.user.check_user_exists(update_data['assigned_to']):
            raise NotFoundException('Такого пользователя не существует!')
        if not await uow.project.is_user_in_project(project_id, update_data['assigned_to']):
            raise PermissionDeniedException('Добавляемого пользователя нет в проекте!')
    old_task = await uow.task.get_task_by_id(task_id)
    old_assignee = old_task.assigned_to if old_task else None
    new_assignee = update_data.get('assigned_to', old_assignee)
    await uow.task.update_task_by_id(project_id, task_id, update_data)
    await delete_cache(task_key(project_id, task_id))
    await delete_cache(project_tasks_key(project_id))
    await delete_cache_by_pattern(user_tasks_pattern(current_user_id))
    if new_assignee is not None and new_assignee != current_user_id:
        await delete_cache_by_pattern(user_tasks_pattern(new_assignee))
    if old_assignee is not None and old_assignee != new_assignee and old_assignee != current_user_id:
        await delete_cache_by_pattern(user_tasks_pattern(old_assignee))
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


async def get_favorite_tasks(uow: UnitOfWork, current_user_id: int, task_filter: TaskFilter | None = None,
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


async def get_task_info(uow: UnitOfWork, project_id: int, current_user_id: int, task_id: int) -> dict:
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
        data['is_favorite'] = False
        await set_cache(key, data, TTL_TASK)
    data['is_favorite'] = await uow.task.is_favorite(current_user_id, project_id, task_id)
    return data


async def get_tasks_user(uow: UnitOfWork, current_user_id: int, task_filter: TaskFilter | None = None, 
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


async def change_status(uow: UnitOfWork, project_id: int, task_id: int, current_user_id: int,
                        task_status: TaskStatus) -> dict:
    """Изменяет статус задачи."""
    if await uow.project.get_project_by_id(project_id) is None:
        raise NotFoundException('Данного проекта не существует!')
    if not await uow.project.is_user_in_project(project_id, current_user_id):
        raise PermissionDeniedException('Текущего пользователя нет в проекте!')
    if not await uow.task.is_task_in_project(project_id, task_id):
        raise NotFoundException('Задачи нет в проекте!')
    task = await uow.task.get_task_by_id(task_id)
    assignee = task.assigned_to if task else None
    is_admin = await uow.project.is_user_admin_or_curator(project_id, current_user_id)
    is_assignee = current_user_id == assignee
    if not (is_admin or is_assignee):
        raise PermissionDeniedException('Не админ и не назначенный на задачу не может менять статус задачи!')
    changed = await uow.task.update_task_status(project_id, task_id, task_status.value)
    if not changed:
        return {'message': 'Статус уже установлен!'}
    if assignee is not None and assignee != current_user_id:
        await delete_cache_by_pattern(user_tasks_pattern(assignee))
    await delete_cache(task_key(project_id, task_id))
    await delete_cache(project_tasks_key(project_id))
    await delete_cache_by_pattern(user_tasks_pattern(current_user_id))
    return {'message': 'Статус обновлен!'}


async def create_task(uow: UnitOfWork, project_id: int, current_user_id: int, task: TaskCreate) -> dict:
    """Создаёт задачу."""
    if await uow.project.get_project_by_id(project_id) is None:
        raise NotFoundException('Данного проекта не существует! ')
    if not await uow.project.is_user_in_project(project_id, current_user_id):
        raise PermissionDeniedException('Текущего пользователя нет в проекте!')
    if not await uow.project.is_user_admin_or_curator(project_id, current_user_id):
        raise PermissionDeniedException('Не админ и не куратор не может создавать задачи!')
    if task.deadline is not None and task.deadline < datetime.date.today():
        raise InvalidDeadlineException('Время дэдлайна не может быть меньше сегодняшнего дня!')
    if task.assigned_to is not None:
        if not await uow.project.is_user_in_project(project_id, task.assigned_to):
            raise PermissionDeniedException('Добавляемого пользователя нет в проекте!')
    result = await uow.task.create_task(project_id, task)
    await uow.session.refresh(result)
    await delete_cache(project_tasks_key(project_id))
    if task.assigned_to is not None:
        await delete_cache_by_pattern(user_tasks_pattern(task.assigned_to))
    return result


async def delete_task(uow: UnitOfWork, project_id: int, task_id: int, current_user_id: int) -> dict:
    """Удаляет задачу."""
    if await uow.project.get_project_by_id(project_id) is None:
        raise NotFoundException('Данного проекта не существует!')
    if not await uow.project.is_user_in_project(project_id, current_user_id):
        raise PermissionDeniedException('Текущего пользователя нет в проекте!')
    if not await uow.task.is_task_in_project(project_id, task_id):
        raise NotFoundException('Задачи нет в проекте!')
    if not await uow.project.is_user_admin_or_curator(project_id, current_user_id):
        raise PermissionDeniedException('Только создатель или куратор может удалить задачу.')
    await uow.task.delete_task(task_id)
    await delete_cache(task_key(project_id, task_id))
    await delete_cache(project_tasks_key(project_id))
    await delete_cache(task_comments_list_key(project_id, task_id))
    return {'message': 'Задача удалена из проекта!'}