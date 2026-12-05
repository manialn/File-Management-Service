from datetime import datetime
from uuid import UUID
from pydantic import BaseModel,ConfigDict
from app.core.enums import FileStatus


class FileResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    filename: str
    status: FileStatus
    created_at: datetime
    updated_at: datetime

class FileListResponse(BaseModel):
    total: int
    page: int
    page_size: int
    items: list[FileResponse]