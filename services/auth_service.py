from core.exceptions import AuthenticationException, ConflictException
from core.security import (create_access_token, async_hash_password, async_verify_password,
                create_refresh_token, decode_token, hash_token)
from core.database import AsyncSessionLocal
from schemas.auth import Token, UserLogin, UserRegister
from core.uow import UnitOfWork
from models.user import UserModel
from datetime import datetime, timezone, timedelta
from core.config import settings

async def login_user(uow: UnitOfWork, user_data: UserLogin) -> Token:
    """Аутентифицирует пользователя и возвращает токен."""
    user = await uow.user.get_by_username(user_data.username_or_email)
    if user is None:
        user = await uow.user.get_by_email(user_data.username_or_email)
    if user is None or not await async_verify_password(user_data.password, user.password_hash):
        raise AuthenticationException('Неверные учётные данные!')
    access_token = create_access_token({'sub': user.user_id, 'username': user.username})
    refresh_token = create_refresh_token({'sub': user.user_id})
    payload = decode_token(refresh_token)
    await uow.token.create(user_id=user.user_id,
                            jti=payload['jti'],
                            token_hash=hash_token(refresh_token),
                            create_date=datetime.now(timezone.utc).replace(tzinfo=None),
                            expires_date=datetime.fromtimestamp(payload['exp'], 
                                                                tz=timezone.utc).replace(tzinfo=None))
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


async def rotate_refresh_token(user: UserModel, payload: dict, uow: UnitOfWork) -> Token:
    """Ротация refresh токена."""
    jti = payload.get('jti')
    if not jti:
        raise AuthenticationException('Неваидный токен!')
    token_row = await uow.token.get_by_jti(jti)
    if token_row is None:
        raise AuthenticationException('Недействительный токен!')
    if token_row.revoked:
        async with AsyncSessionLocal() as session:
            async with UnitOfWork(session) as uow:
                await uow.token.revoke_all_by_user(user.user_id)
        raise AuthenticationException('Обнаружено повторное использование токена!')
    if token_row.expires_date <= datetime.now(timezone.utc).replace(tzinfo=None):
        raise AuthenticationException('Срок действия токена истек!')
    new_access = create_access_token({'sub': user.user_id, 'username': user.username})
    new_refresh = create_refresh_token({'sub': user.user_id})
    new_payload = decode_token(new_refresh)
    await uow.token.revoke(jti, new_payload['jti'])
    await uow.token.create(user_id=user.user_id, 
                            jti=new_payload['jti'], 
                            token_hash=hash_token(new_refresh),
                            create_date=datetime.now(timezone.utc).replace(tzinfo=None),
                            expires_date=(datetime.now(timezone.utc) + 
                                        timedelta(days=settings.REFRESH_TOKEN_EXPIRE_DAYS)).replace(tzinfo=None),
                            replaced_by_jti=None)
    return Token(
        access_token=new_access, 
        refresh_token=new_refresh
    )