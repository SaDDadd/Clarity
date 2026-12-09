from pydantic import BaseModel, ConfigDict, Field, EmailStr
from sqlalchemy import func
from schemas.common import ProjectRole
import datetime

class ProjectBase(BaseModel):
    project_name: str = Field(min_length=1, max_length=100)
    project_description: str | None = Field(default=None, max_length=1000)

class ProjectCreate(ProjectBase):
    created_date: datetime.datetime | None = Field(default=func.now())

class ProjectUpdate(BaseModel):
    project_name: str | None = Field(default=None, min_length=1, max_length=100)
    project_description: str | None = Field(default=None, max_length=1000)

class ProjectMemberCheck(BaseModel):
    project_id: int
    user_id: int

class ProjectMembers(BaseModel):
    user_id: int
    username: set
    email: EmailStr
    role_project: ProjectRole

class AddMemberRequest(BaseModel):
    user_id: int

class UserProjectResponse(BaseModel):
    project_id: int
    project_name: str
    project_description: str | None
    admin_id: int
    member_ids: list[int] | None = None
    role: ProjectRole | None = None
    model_config = ConfigDict(from_attributes=True, extra='ignore')

class TransferAdminRequest(BaseModel):
    new_admin_id: int