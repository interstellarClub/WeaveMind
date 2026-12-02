from datetime import datetime

from pydantic import BaseModel, Field


class LoginRequest(BaseModel):
    username: str = Field(min_length=1, max_length=120)
    password: str = Field(min_length=8, max_length=256)


class UserResponse(BaseModel):
    id: str
    username: str
    display_name: str
    status: str
    created_at: datetime


class LoginResponse(BaseModel):
    user: UserResponse
    expires_at: datetime

