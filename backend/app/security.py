"""安全与鉴权模块：密码哈希（bcrypt）+ Token 签发校验（JWT）+ 角色依赖（RBAC）。

知识点：
1. 为什么密码不能明文存库？
   - 万一数据库文件泄露，明文密码会被直接拿去撞库。
   - bcrypt 是单向哈希且自带随机"盐（salt）"，相同密码每次算出的哈希都不同，无法反推原密码。
2. 什么是 JWT（JSON Web Token）？
   - 由三段用点号连接的字符串组成：Header.Payload.Signature
   - Payload 里放用户 ID、角色、过期时间（Base64 编码，不放敏感信息）；
   - Signature 用服务端独有的 SECRET_KEY 签名；别人只要改了 Payload（比如把 student 改成 admin），验签就会立刻失败。
3. FastAPI 依赖注入（Depends）：
   - 路由函数只要声明 `user: User = Depends(require_admin)`，FastAPI 就会在进入函数前自动完成"取 Token → 验签 → 查用户 → 验管理员角色"一整套流程。
"""
from datetime import datetime, timedelta, timezone

import bcrypt
import jwt
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from .config import settings
from .database import get_db
from .models import User

ALGORITHM = "HS256"

# HTTPBearer 会自动从请求头读取 `Authorization: Bearer <token>`
# 并且会在 Swagger /docs 页面右上角自动生成一个 "Authorize" 锁图标，方便测试！
bearer_scheme = HTTPBearer(auto_error=False)


def hash_password(password: str) -> str:
    """将明文密码加盐哈希后转为 UTF-8 字符串存库。"""
    salt = bcrypt.gensalt()
    return bcrypt.hashpw(password.encode("utf-8"), salt).decode("utf-8")


def verify_password(password: str, password_hash: str) -> bool:
    """校验用户输入的明文密码是否与数据库哈希匹配。"""
    try:
        return bcrypt.checkpw(password.encode("utf-8"), password_hash.encode("utf-8"))
    except ValueError:
        return False


def create_access_token(user_id: int, role: str) -> str:
    """签发有时效的 JWT Token。"""
    now = datetime.now(timezone.utc)
    payload = {
        "sub": str(user_id),  # JWT 标准字段：Subject（主题，这里存用户 ID）
        "role": role,
        "iat": now,
        "exp": now + timedelta(minutes=settings.access_token_expire_minutes),
    }
    return jwt.encode(payload, settings.secret_key, algorithm=ALGORITHM)


def decode_access_token(token: str) -> dict:
    """校验签名与有效期，失败统一抛 401。"""
    try:
        return jwt.decode(token, settings.secret_key, algorithms=[ALGORITHM])
    except jwt.ExpiredSignatureError as exc:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="登录已过期，请重新登录") from exc
    except jwt.InvalidTokenError as exc:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="无效的登录凭证") from exc


def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    db: Session = Depends(get_db),
) -> User:
    """FastAPI 依赖：要求已登录，返回当前 User 对象。"""
    if credentials is None or credentials.scheme.lower() != "bearer":
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="请先登录")

    payload = decode_access_token(credentials.credentials)
    sub = payload.get("sub")
    if not sub or not str(sub).isdigit():
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="无效的登录凭证")

    user = db.get(User, int(sub))
    if user is None:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="用户不存在")
    if not user.is_active:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="账号已被禁用")
    return user


def require_admin(current_user: User = Depends(get_current_user)) -> User:
    """FastAPI 依赖：要求已登录且角色为 admin（基于角色的访问控制 RBAC）。"""
    if current_user.role != "admin":
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="仅管理员可执行此操作")
    return current_user
