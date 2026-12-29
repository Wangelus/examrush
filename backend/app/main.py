"""应用入口。

请求的一生：浏览器 → CORS 中间件 → 路由函数(含 Depends 鉴权) → (Service) → 数据库 → 返回 JSON
启动命令（在 backend 目录下）：
    .venv\\Scripts\\uvicorn app.main:app --reload
然后打开 http://127.0.0.1:8000/docs 可以看到自动生成的接口文档（Swagger）。
"""
from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from . import models
from .config import settings
from .database import Base, SessionLocal, engine, get_db
from .routers import ai, auth, community, exams, export, imports, practice, questions, stats, subjects, wrongbook
from .security import hash_password


def ensure_default_admin(db: Session) -> None:
    """首次启动时自动创建默认管理员账号，保证开箱即用。"""
    exists = db.scalar(select(models.User).where(models.User.username == settings.admin_username))
    if exists is None:
        db.add(
            models.User(
                username=settings.admin_username,
                password_hash=hash_password(settings.admin_password),
                nickname="系统管理员",
                role="admin",
            )
        )
        db.commit()


@asynccontextmanager
async def lifespan(_: FastAPI):
    """生命周期钩子：服务启动时执行一次。"""
    Base.metadata.create_all(bind=engine)
    with SessionLocal() as db:
        ensure_default_admin(db)
    yield


app = FastAPI(title=settings.app_name, version="0.6.0", lifespan=lifespan)

# 知识点：跨域（CORS）
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# 挂载业务路由
app.include_router(auth.router)
app.include_router(subjects.router)
app.include_router(questions.router)
app.include_router(imports.router)
app.include_router(practice.router)
app.include_router(exams.router)
app.include_router(wrongbook.router)
app.include_router(ai.router)
app.include_router(export.router)
app.include_router(stats.router)
app.include_router(community.router)


@app.get("/api/health", tags=["系统"])
def health(db: Session = Depends(get_db)):
    """健康检查：前端用它确认后端是否在线，顺便返回各表的行数。"""
    counts = {
        table.__tablename__: db.scalar(select(func.count()).select_from(table))
        for table in (models.User, models.Subject, models.Question)
    }
    return {"status": "ok", "app": settings.app_name, "tables": counts}
