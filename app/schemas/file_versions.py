from datetime import datetime
from uuid import UUID
from pydantic import BaseModel,ConfigDict


class FileVersionResponse(BaseModel):
    id: UUID
    version_number: int
    content_type: str
    file_size: int
    checksum: str
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class FileVersionListResponse(BaseModel):
    total: int
    page: int
    page_size: int
    items: list[FileVersionResponse]

class FileVersionCompareResponse(BaseModel):
    version_a: FileVersionResponse
    version_b: FileVersionResponse
    size_difference: int
    checksum_match: bool
    content_type_match: bool