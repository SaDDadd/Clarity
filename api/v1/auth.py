from fastapi import APIRouter, Depends, Response, Request
from fastapi.security import OAuth2PasswordRequestForm

from core.config import settings
from core.dependencies import get_uow, current_user_for_refresh, refresh_token_payload, decode_token
from core.uow import UnitOfWork
from models.user import UserModel
from schemas.auth import AccessToken, UserLogin, UserRegister
from services.auth_service import login_user, register_user, rotate_refresh_token
from core.exceptions import AuthenticationException


router = APIRouter()

_COOKIE_MAX_AGE = settings.REFRESH_TOKEN_EXPIRE_DAYS * 24 * 60 * 60


def _set_refresh_cookie(response: Response, refresh_token: str) -> None:
    response.set_cookie(
        key=settings.REFRESH_COOKIE_NAME,
        value=refresh_token,
        max_age=_COOKIE_MAX_AGE,
        httponly=True,
        secure=settings.REFRESH_COOKIE_SECURE,
        samesite=settings.REFRESH_COOKIE_SAMESITE,
        path=settings.REFRESH_COOKIE_PATH,
        domain=settings.REFRESH_COOKIE_DOMAIN
    )


def _clear_refresh_cookie(response: Response) -> None:
    response.delete_cookie(
        key=settings.REFRESH_COOKIE_NAME,
        path=settings.REFRESH_COOKIE_PATH,
        domain=settings.REFRESH_COOKIE_DOMAIN
    )


@router.post('/auth/register', response_model=dict, tags=['Аутентификация'], 
             summary='Регистрация пользователя', status_code=201)
async def user_registration_endpoint(user: UserRegister, uow: UnitOfWork = Depends(get_uow)):
    """Регистрация пользователя."""
    return await register_user(uow, user)


@router.post('/auth/login', response_model=AccessToken, tags=['Аутентификация'], 
             summary='Логин пользователя')
async def user_log_endpoint(user: UserLogin, response: Response, uow: UnitOfWork = Depends(get_uow)):
    """Логин пользователя."""
    tokens = await login_user(uow, user)
    _set_refresh_cookie(response, tokens.refresh_token)
    return AccessToken(access_token=tokens.access_token)


@router.post('/auth/token', response_model=dict, tags=['Аутентификация'], summary='Логин для Swagger')
async def login_user_swagger(response: Response, data: OAuth2PasswordRequestForm = Depends(),
                            uow: UnitOfWork = Depends(get_uow)):
    """Логин пользователя через Swagger."""
    user = UserLogin(username_or_email=data.username, password=data.password)
    tokens = await login_user(uow, user)
    _set_refresh_cookie(response, tokens.refresh_token)
    return {'access_token': tokens.access_token, 'token_type': 'bearer'}


@router.post('/auth/refresh', response_model=AccessToken, tags=['Аутентификация'], summary='Выдача refresh токена')
async def refresh_jwt(response: Response, user: UserModel = Depends(current_user_for_refresh), 
                      payload: dict = Depends(refresh_token_payload), uow: UnitOfWork = Depends(get_uow)):
    """Выдача refresh токена."""
    tokens = await rotate_refresh_token(user, payload, uow)
    _set_refresh_cookie(response, tokens.refresh_token)
    return AccessToken(access_token=tokens.access_token)


@router.post('/auth/logout', response_model=dict, tags=['Аутентификация'], summary='Выход')
async def logout(response: Response, request: Request, payload: dict = Depends(refresh_token_payload), 
                 uow: UnitOfWork = Depends(get_uow)):
    """Выход с очищением refresh токена."""
    token = request.cookies.get(settings.REFRESH_COOKIE_NAME)
    if token:
        try:
            payload = decode_token(token)
            if jti := payload.get('jti'):
                """Отмечаем отозванным."""
                await uow.token.revoke(jti)
        except AuthenticationException:
            pass
    _clear_refresh_cookie(response)
    return {'message': 'Выход выполнен'}