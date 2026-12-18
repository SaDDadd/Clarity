from core.uow import UnitOfWork
from core.exceptions import NotFoundException, PermissionDeniedException, ConflictException
from cache.cache_keys import task_comments_list_key
from cache.cache_service import delete_cache
from core.filters import CommentFilter
from fastapi_pagination import Params, Page
from schemas.comment import TaskCommentResponse
from schemas.common import AuditAction, Essense
from models.user import UserModel


async def update_comment(uow: UnitOfWork, project_id: int, task_id: int, comment_id: int,
                        message: str, current_user: UserModel) -> dict:
    """Обновить комментарий."""
    if await uow.project.get_project_by_id(project_id) is None:
        raise NotFoundException('Данного проекта не существует!')
    if not await uow.project.is_user_in_project(project_id, current_user.user_id):
        raise PermissionDeniedException('Текущего пользователя нет в проекте!')
    if not await uow.task.is_task_in_project(project_id, task_id):
        raise NotFoundException('Задачи нет в проекте!')
    comment = await uow.comment.get_comment_by_id(comment_id)
    if (not comment.author_id == current_user.user_id) or \
            (not await uow.project.is_user_admin_or_curator(project_id, current_user.user_id)):
        raise PermissionDeniedException('Только автор, куратор или админ могут изменять комментарий!')
    if comment is None:
        raise NotFoundException('Комментарий не найден!')
    if comment.project_id != project_id or comment.task_id != task_id:
        raise ConflictException('Данные не подходят!')
    if message == comment.comment_text:
        return {'message': 'Комментарий не изменился!'}
    old_value = comment.comment_text
    await uow.comment.update_comment(comment_id, message)
    await uow.audit.add_log(project_id=project_id, 
                            action=AuditAction.CHANGES, 
                            performer_name=current_user.username,
                            old_value=old_value,
                            new_value=message,
                            essence=Essense.COMMENT)
    await delete_cache(task_comments_list_key(project_id, task_id))
    return {'message': 'Комментарий обновлен!'}


async def get_task_comments(uow: UnitOfWork, project_id: int, task_id: int, current_user_id: int,
                                comment_filter: CommentFilter | None = None, 
                                params: Params | None = None) -> Page[dict]:
    """Список комментариев задачи."""
    if await uow.project.get_project_by_id(project_id) is None:
        raise NotFoundException('Данного проекта не существует!')
    if not await uow.project.is_user_in_project(project_id, current_user_id):
        raise PermissionDeniedException('Текущего пользователя нет в проекте!')
    if not await uow.task.is_task_in_project(project_id, task_id):
        raise NotFoundException('Задачи нет в проекте!')
    result = await uow.comment.get_task_comments(project_id, task_id, comment_filter, params)
    items = [TaskCommentResponse.model_validate(comment).model_dump(mode='json') for comment in result.items]
    return Page[TaskCommentResponse](
        items=items,
        total=result.total,
        page=result.page,
        size=result.size,
        pages=result.pages
    )


async def create_task_comment(uow: UnitOfWork, project_id: int, task_id: int,
                              message: str, current_user: UserModel) -> dict:
    """Создаёт комментарий."""
    if await uow.project.get_project_by_id(project_id) is None:
        raise NotFoundException('Данного проекта не существует!')
    if not await uow.project.is_user_in_project(project_id, current_user.user_id):
        raise PermissionDeniedException('Текущего пользователя нет в проекте!')
    if not await uow.task.is_task_in_project(project_id, task_id):
        raise NotFoundException('Задачи нет в проекте!')
    result = await uow.comment.create_comment(project_id, task_id, current_user.user_id, message)
    await uow.session.refresh(result)
    await uow.audit.add_log(project_id=project_id, 
                            action=AuditAction.CREATE, 
                            performer_name=current_user.username,
                            essence=Essense.COMMENT)
    await delete_cache(task_comments_list_key(project_id, task_id))
    return result


async def delete_task_comment(uow: UnitOfWork, project_id: int, task_id: int, comment_id: int,
                              current_user: UserModel) -> dict:
    """Удалить комментарий у задачи."""
    if await uow.project.get_project_by_id(project_id) is None:
        raise NotFoundException('Данного проекта не существует!')
    if not await uow.project.is_user_in_project(project_id, current_user.user_id):
        raise PermissionDeniedException('Текущего пользователя нет в проекте!')
    if not await uow.task.is_task_in_project(project_id, task_id):
        raise NotFoundException('Задачи нет в проекте!')
    comment_info = await uow.comment.get_comment_by_id(comment_id)
    if (not comment_info.author_id == current_user.user_id) or \
        (not await uow.project.is_user_admin_or_curator(project_id, current_user.user_id)):
        raise PermissionDeniedException('Только автор, куратор или дамин могут удалять комментарии!')
    if comment_info is None:
        raise NotFoundException('Комментарий не найден!')
    if comment_info.project_id != project_id or comment_info.task_id != task_id:
        raise ConflictException('Данные не подходят!')
    await uow.comment.delete_comment(comment_id)
    await uow.audit.add_log(project_id=project_id, 
                            action=AuditAction.DELETE, 
                            performer_name=current_user.username,
                            essence=Essense.COMMENT)
    await delete_cache(task_comments_list_key(project_id, task_id))
    return {'message': 'Комментарий удален!'}