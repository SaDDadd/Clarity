from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, update
from models.refresh_token import RefreshTokenModel
from models.user import UserModel
import datetime


class RefreshTokenRepository:
    def __init__(self, session: AsyncSession):
        self.session = session


    async def get_by_jti(self, jti: str) -> RefreshTokenModel | None:
        """Возращаем токен по jti."""
        result = await self.session.execute(select(RefreshTokenModel).where(
            RefreshTokenModel.jti == jti))
        return result.scalar_one_or_none()


    async def revoke(self, jti: str, replaced_by_jti: str | None = None) -> bool:
        """Отмечаем токен отозванным."""
        result = await self.session.execute(update(RefreshTokenModel).where(
            RefreshTokenModel.jti == jti).values(
                revoked=True, replaced_by_jti=replaced_by_jti
            ))
        await self.session.flush()
        return result.rowcount > 0


    async def revoke_all_by_user(self, user_id: int) -> int:
        """Отзыв всех активных токенов пользователя."""
        result = await self.session.execute(update(RefreshTokenModel).where(
            RefreshTokenModel.user_id == user_id, 
            RefreshTokenModel.revoked.is_(False)).values(revoked=True))
        await self.session.flush()
        return result.rowcount


    async def create(self, user_id: int, jti: str, token_hash: str, create_date: datetime.datetime,  
                     expires_date: datetime.datetime, replaced_by_jti: str | None = None) -> RefreshTokenModel:
        """Создание записи о выданном refresh токене."""
        token = RefreshTokenModel(user_id=user_id, 
                                  jti=jti,
                                  token_hash=token_hash,
                                  create_date=create_date,
                                  expires_date=expires_date,
                                  revoked=False,
                                  replaced_by_jti=replaced_by_jti)
        self.session.add(token)
        await self.session.flush()
        return token