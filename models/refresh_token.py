from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy import ForeignKey, String
from core.database import Base
import datetime

class RefreshTokenModel(Base):
    __tablename__ = 'refresh_tokens'
    
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey('users.user_id', ondelete='CASCADE'), nullable=False)
    token_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    jti: Mapped[str] = mapped_column(String(34), nullable=False)
    create_date: Mapped[datetime.datetime] = mapped_column(nullable=False)
    expires_date: Mapped[datetime.datetime] = mapped_column(nullable=False)
    revoked: Mapped[bool] = mapped_column(default=False, nullable=False, server_default='0')
    replaced_by_jti: Mapped[str | None] = mapped_column(String(36), server_default=None, nullable=True)




    