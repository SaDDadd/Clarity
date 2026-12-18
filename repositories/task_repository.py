from sqlalchemy import select, update, delete
from sqlalchemy.ext.asyncio import AsyncSession

from models.task import TaskModel
from models.task_favorites import TaskFavoritesModel
from models.project_members import ProjectMemberModel
from models.performers import Performers
from schemas.task import TaskCreate, TaskResponse
from core.filters import TaskFilter
from fastapi_pagination import Page, Params
from fastapi_pagination.ext.sqlalchemy import apaginate
from sqlalchemy.exc import IntegrityError


class TaskRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session


    async def assign_task(self, user_ids: list[int], project_id: int, task_id: int) -> bool:
        """Назначить задачу пользователям."""
        task = await self.get_task_by_id(task_id)
        if task is None:
            return False
        await self.session.execute(delete(Performers).where(Performers.task_id == task_id))
        if user_ids:
            self.session.add_all([Performers(project_id=project_id, 
                                            task_id=task_id, 
                                            user_id=user_id) for user_id in set(user_ids)])
            await self.session.flush()
            return True


    async def update_task_by_id(self, project_id: int, task_id: int, data: dict) -> bool:
        """Обновить задачу по ID."""
        assign_to = data.pop('assigned_to', None)
        changed = False
        if data:
            result = await self.session.execute(
                update(TaskModel)
                .values(data)
                .where(
                    TaskModel.project_id == project_id,
                    TaskModel.task_id == task_id
                )
            )
            await self.session.flush()
            return result.rowcount > 0 
        if assign_to is not None:
            await self.assign_task(assign_to, project_id, task_id)
            changed = True
        return changed


    async def update_task_status(self, project_id: int, task_id: int, task_status: str) -> bool:
        """Обновить статус задачи."""
        result = await self.session.execute(
            update(TaskModel)
            .values(task_status=task_status)
            .where(
                TaskModel.project_id == project_id,
                TaskModel.task_id == task_id,
                TaskModel.task_status != task_status
            )
        )
        await self.session.flush()
        return result.rowcount > 0


    async def get_tasks_by_user(self, assigned_to: int, filter: TaskFilter | None = None, 
                                params: Params | None = None) -> Page[TaskModel]:
        """Получить все задачи пользователя."""
        query = select(TaskModel).join(Performers, 
                                       Performers.task_id == TaskModel.task_id).where(
                Performers.user_id == assigned_to
            ).order_by(
                TaskModel.task_id
            )
        if filter:
            query = filter.filter(query)
        return await apaginate(self.session, query, params=params)


    async def get_all_tasks_for_user(self, user_id: int, filter: TaskFilter | None = None, 
                                     params: Params | None = None) -> Page[TaskModel]:
        """Получить все задачи пользователя."""
        query = (
            select(TaskModel)
            .join(ProjectMemberModel, ProjectMemberModel.project_id == TaskModel.project_id)
            .where(ProjectMemberModel.user_id == user_id)
            .order_by(TaskModel.task_id)
        )
        if filter:
            query = filter.filter(query)
        return await apaginate(self.session, query, params=params)


    async def get_favorite_tasks_for_user(self, user_id: int, filter: TaskFilter | None,
                                          params: Params | None = None) -> Page[TaskResponse]:
        """Получить избранные задачи."""
        query = select(TaskModel).join(
            TaskFavoritesModel, (TaskFavoritesModel.task_id == TaskModel.task_id) &
            (TaskFavoritesModel.project_id == TaskModel.project_id),
        ).where(
            TaskFavoritesModel.user_id == user_id
        ).order_by(
            TaskModel.task_id
        )
        if filter: 
            query = filter.filter(query)
        return await apaginate(self.session, query, params=params)


    async def add_favorite(self, user_id: int, project_id: int, task_id: int) -> bool:
        """Добавить в избранное задачу."""
        self.session.add(TaskFavoritesModel(user_id=user_id,
                                            project_id=project_id,
                                            task_id=task_id))
        try:
            await self.session.flush()
        except IntegrityError:
            await self.session.rollback()


    async def remove_favorite(self, user_id: int, project_id: int, task_id: int) -> bool:
        """Убрать из избранного."""
        result = await self.session.execute(delete(TaskFavoritesModel).where(
            TaskFavoritesModel.user_id == user_id,
            TaskFavoritesModel.project_id == project_id,
            TaskFavoritesModel.task_id == task_id
            )
        )
        await self.session.flush()
        return result.rowcount > 0


    async def is_favorite(self, user_id: int, project_id: int, task_id: int) -> bool:
        """Есть ли задача у пользователя в избранном."""
        result = await self.session.execute(select(
            TaskFavoritesModel.user_id).where(
                TaskFavoritesModel.user_id == user_id,
                TaskFavoritesModel.project_id == project_id,
                TaskFavoritesModel.task_id == task_id
            )
        )
        return result.scalar_one_or_none() is not None


    async def toggle_favorite(self, user_id: int, project_id: int, task_id: int) -> bool:
        """Поменять статус в избранном."""
        if await self.is_favorite(user_id, project_id, task_id):
            await self.remove_favorite(user_id, project_id, task_id)
            return False
        await self.add_favorite(user_id, project_id, task_id)
        return True


    async def get_favorite_task_ids(self, user_id: int, task_ids: list[int]) -> set[int]:
        """Список избранных задач."""
        if not task_ids:
            return set()
        result = await self.session.execute(select(TaskFavoritesModel.task_id).where(
            TaskFavoritesModel.user_id == user_id,
            TaskFavoritesModel.task_id.in_(task_ids)
            )
        )
        return set(result.scalars().all())


    async def get_task_by_id(self, task_id: int) -> TaskModel | None:
        """Получить задачу по ID."""
        result = await self.session.execute(
            select(TaskModel)
            .where(
                TaskModel.task_id == task_id
            )
        )
        task = result.scalar_one_or_none()
        return task


    async def get_project_tasks(self, project_id: int, filter: TaskFilter | None = None, 
                                params: Params | None = None) -> Page[TaskModel]:
        """Получить все задачи проекта."""
        query = select(TaskModel).where(
                TaskModel.project_id == project_id
            ).order_by(
                TaskModel.task_id
            )
        if filter:
            query = filter.filter(query)
        return await apaginate(self.session, query, params=params)


    async def create_task(self, project_id: int, task: TaskCreate) -> TaskModel:
        """Создать задачу."""
        result = TaskModel(
            title=task.title,
            task_description=task.task_description,
            task_status=task.task_status.value,
            task_priority=task.task_priority.value,
            project_id=project_id,
            deadline=task.deadline
        )
        self.session.add(result)
        await self.session.flush()
        if task.assigned_to:
            self.session.add_all([Performers(project_id=project_id, 
                                 task_id=result.task_id,
                                 user_id=user_id) for user_id in set(task.assigned_to)
                                 ])
            await self.session.flush()
        return result


    async def delete_task(self, task_id: int) -> bool:
        """Удалить задачу."""
        result = await self.get_task_by_id(task_id)
        if result:
            await self.session.delete(result)
            await self.session.flush()
            return True
        return False


    async def is_task_in_project(self, project_id: int, task_id: int) -> bool:
        """Проверить, принадлежит ли задача проекту."""
        result = await self.session.execute(
            select(TaskModel)
            .where(
                TaskModel.project_id == project_id,
                TaskModel.task_id == task_id
            )
        )
        task = result.scalar_one_or_none()
        if task is None:
            return False
        else:
            return True


    async def get_performer_ids(self, task_ids: list[int]) -> dict[int, list[int]]:
        """Получаем id всех исполнителей."""
        if not task_ids:
            return {}
        result = await self.session.execute(
            select(Performers.task_id, Performers.user_id)
            .where(Performers.task_id.in_(task_ids))
            .order_by(Performers.task_id, Performers.user_id)
        )
        mapping: dict[int, list[int]] = {}
        for task_id, user_id in result.all():
            mapping.setdefault(task_id, []).append(user_id)
        return mapping