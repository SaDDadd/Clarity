from fastapi import Response
from core.exceptions import AuthenticationException, ConflictException
from core.security import create_access_token, async_hash_password, async_verify_password, \
                create_refresh_token, decode_token
from schemas.auth import Token, UserLogin, UserRegister
from core.uow import UnitOfWork
from models.user import UserModel
import datetime

async def login_user(uow: UnitOfWork, user_data: UserLogin) -> Token:
    """Аутентифицирует пользователя и возвращает токен."""
    user = await uow.user.get_by_username(user_data.username_or_email)
    if user is None:
        user = await uow.user.get_by_email(user_data.username_or_email)
    if user is None or not await async_verify_password(user_data.password, user.password_hash):
        raise AuthenticationException('Неверные учётные данные!')
    access_token = create_access_token({'sub': user.user_id, 'username': user.username})
    refresh_token = create_refresh_token({'sub': user.user_id})
    return Token(
        access_token=access_token,
        refresh_token=refresh_token
    )


async def register_user(uow: UnitOfWork, user_data: UserRegister) -> dict:
    """Регистрация пользователя."""
    if await uow.user.check_user_exists_by_username(user_data.username):
        raise ConflictException('Имя пользователя уже существует!')
    elif await uow.user.check_user_exists_by_email(user_data.email):
        raise ConflictException('Email пользователя уже существует!')
    hashed_password = await async_hash_password(user_data.password)
    await uow.user.create_user(user_data.username, user_data.email, hashed_password)
    return {'message': 'Пользователь создан!'}


async def refresh_tokens(response: Response, user: UserModel, payload: dict, uow: UnitOfWork) -> Token:
    """"""
    jti = payload.get('jti')
    token_row = await uow.token.get_token_by_jti(jti)
    if token_row is None or token_row.revoked:
        await uow.token.revoke_all_for_user()
        raise AuthenticationException('Токен отозван или уже использован. Войдите снова.')
    if token_row.expires_date <= datetime.utcnow():
        raise AuthenticationException('Срок действия токена истек.')
    new_token = await refresh_tokens(user)
    new_payload = decode_token(new_token.refresh_token)
    await uow.token.revoke()
    await uow.token.create()
    _set_refreah_cookie()
    return 

    

    