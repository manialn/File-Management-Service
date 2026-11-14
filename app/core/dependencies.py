from typing import Annotated
from uuid import UUID
from fastapi import Depends,HTTPException,status
from fastapi.security import OAuth2PasswordRequestForm,OAuth2PasswordBearer
from sqlalchemy.ext.asyncio import AsyncSession
from app.database import get_db

#db_dependency
db_dependency = Annotated[AsyncSession,Depends(get_db)]

#form
form_data = Annotated[OAuth2PasswordRequestForm,Depends()]