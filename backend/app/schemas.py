"""Pydantic 数据校验模式（Schema）。

知识点：Model（ORM）和 Schema（Pydantic）为什么要分开？
- Model 对应数据库表，包含 password_hash 等敏感字段；
- Schema 负责"接口输入校验"和"接口输出过滤"：
  1. 输入校验：比如用户名长度 3~30、密码至少 6 位，不合法 FastAPI 自动返回 422；
  2. 输出过滤：UserOut 里没有 password_hash，从根源上杜绝密码哈希被误发到前端。
"""
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class RegisterRequest(BaseModel):
    username: str = Field(..., min_length=3, max_length=30, pattern=r"^[a-zA-Z0-9_]+$", description="仅支持字母、数字、下划线")
    password: str = Field(..., min_length=6, max_length=64)
    nickname: str = Field(default="", max_length=50)


class LoginRequest(BaseModel):
    username: str = Field(..., min_length=1, max_length=50)
    password: str = Field(..., min_length=1, max_length=64)


class UserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    username: str
    nickname: str
    role: str
    is_active: bool
    created_at: datetime


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: UserOut


class UserAdminUpdate(BaseModel):
    role: Literal["student", "admin"] | None = None
    is_active: bool | None = None
