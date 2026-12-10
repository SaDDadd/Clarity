from pydantic import BaseModel
from schemas.common import AuditAction, Essense
import datetime

class AuditlogsResponse(BaseModel):
    id: int
    action: AuditAction
    performer_name: str
    assignee_name: str | None = None
    essence: Essense
    create_date: datetime.datetime
    old_value: str | None = None
    new_value: str | None = None
