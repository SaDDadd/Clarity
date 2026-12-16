from fastapi import APIRouter, Depends

from core.dependencies import current_user, get_uow
from core.uow import UnitOfWork
from models.user import UserModel
from schemas.user import (UpdateEmailRequest, UpdateUsernameRequest, UpdatePasswordRequest, 
                            UserResponse, UserSearchResponse)
from services.user_service import (update_user_email, update_user_username, update_user_password, 
                                   search_by_username, delete_profile, get_profile_info, get_user_by_id,
                                   upload_image)
from fastapi_pagination import Params, Page


router = APIRouter()


@router.put('/profile/username', response_model=dict, tags=['Изменения профиля'],
            summary='Обновить имя пользователя')
async def update_username_endpoint(request: UpdateUsernameRequest,
                                   current_user: UserModel = Depends(current_user),
                                   uow: UnitOfWork = Depends(get_uow)):
    """Обновляет имя текущего пользователя."""
    return await update_user_username(uow, request, current_user.user_id)


@router.put('/profile/email', response_model=dict, tags=['Изменения профиля'],
            summary='Обновить email пользователя')
async def update_email_endpoint(request: UpdateEmailRequest,
                                current_user: UserModel = Depends(current_user),
                                uow: UnitOfWork = Depends(get_uow)):
    """Обновляет email текущего пользователя."""
    return await update_user_email(uow, request, current_user.user_id)


@router.get('/profile', response_model=UserResponse, tags=['Изменения профиля'],
            summary='Получить информацию о пользователе')
async def get_profile_endpoint(current_user: UserModel = Depends(current_user)):
    """Возвращает данные текущего пользователя."""
    # Добавить возврат картинки пользователя
    return await get_profile_info(current_user)


@router.get('/users/search', response_model = Page[UserSearchResponse], 
            tags=['Пользователи'], summary='Поиск пользователя по нику')
async def search_users(search_user: str, params: Params = Depends(), uow: UnitOfWork = Depends(get_uow)):
    """Поиск пользователей."""
    return await search_by_username(uow, search_user, params)


@router.get('/users/{user_id}', response_model=UserSearchResponse, 
            tags=['Пользователи'], summary='Получить пользователя по ID')
async def get_user_by_id_endpoint(user_id: int, uow: UnitOfWork = Depends(get_uow)):
    """Возвращает публичную карточку пользователя (id, username, email)."""
    # Добавить возврат картинки пользователя
    return await get_user_by_id(uow, user_id)


@router.patch('/profile/password', response_model=dict, tags=['Изменения профиля'],
              summary='Обновить пароль пользователя')
async def update_password_endpoint(request: UpdatePasswordRequest,
                                   current_user: UserModel = Depends(current_user),
                                   uow: UnitOfWork = Depends(get_uow)):
    """Обновляет пароль текущего пользователя."""
    return await update_user_password(uow, request, current_user.user_id)


@router.delete('/profile', response_model=dict, tags=['Изменения профиля'], summary='Удаление профиля')
async def delete_profile_endpoint(current_user: UserModel = Depends(current_user), 
                                  uow: UnitOfWork = Depends(get_uow)):
    """Удаление провиля пользователя."""
    return await delete_profile(uow, current_user.user_id)


@router.post('/upload/image', response_model=, tags=['Изменения профиля'], summary='Загрузка картинки профиля')
async def upload_profile_image_endpoint(current_user: UserModel = Depends(current_user), 
                                        uow: UnitOfWork = Depends(get_uow)):
    """Загрузка картинки профиля пользователя."""
    # Дроделать
    return await upload_image(uow, current_user)