from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from models.refresh_token import RefreshTokenModel
from models.user import UserModel
import datetime


class RefreshTokenRepository:
    def __init__(self, session: AsyncSession):
        self.session = session


    async def get_token_by_jti(self, jti: str) -> RefreshTokenModel | None:
        """Возращаем токен по jti."""
        result = await self.session.execute(select(RefreshTokenModel).where(
            RefreshTokenModel.jti == jti))
        return result.scalar_one_or_none()


    async def revoke_all_for_user(user: UserModel):
        """Отзыв всех токенов пользователя."""


    async def revoke():
        """"""


    async def create(user_id: int, jti: str, token_hash: str, 
                     expires_date: datetime.datetime, replaced_by_jti: str):
        """"""