"""应用入口。

请求的一生：浏览器 → CORS 中间件 → 路由函数 → (Service) → 数据库 → 返回 JSON
启动命令（在 backend 目录下）：
    .venv\\Scripts\\uvicorn app.main:app --reload
然后打开 http://127.0.0.1:8000/docs 可以看到自动生成的接口文档（Swagger）。
"""
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import func, select

from . import models
from .config import settings
from .database import Base, SessionLocal, engine


@asynccontextmanager
async def lifespan(_: FastAPI):
    """生命周期钩子：服务启动时执行一次。"""
    Base.metadata.create_all(bind=engine)  # 表不存在就自动建（已存在则跳过）
    yield


app = FastAPI(title=settings.app_name, version="0.1.0", lifespan=lifespan)

# 知识点：跨域（CORS）
# 开发时前端在 5173 端口、后端在 8000 端口，浏览器认为这是"两个不同的网站"，
# 默认会拦截前端对后端的请求。这里明确告诉浏览器：允许这些前端地址访问。
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/api/health", tags=["系统"])
def health():
    """健康检查：前端用它确认后端是否在线，顺便返回各表的行数。"""
    with SessionLocal() as db:
        counts = {
            table.__tablename__: db.scalar(select(func.count()).select_from(table))
            for table in (models.User, models.Subject, models.Question)
        }
    return {"status": "ok", "app": settings.app_name, "tables": counts}
