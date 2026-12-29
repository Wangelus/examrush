"""应用入口（支持开发期前后端分离 + 交付期单端口静态托管 Vue SPA）。

请求的一生：浏览器 → CORS 中间件 → 路由函数(含 Depends 鉴权) → Service → SQLite → JSON
- 开发模式：前端 Vite(:5173) 代理 /api → FastAPI(:8000)
- 交付模式：npm run build 生成 frontend/dist 后，FastAPI 直接在 8000 端口托管页面与接口，
  老师电脑双击 start.bat 即可单端口开箱运行。
"""
from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from . import models
from .config import BASE_DIR, settings
from .database import Base, SessionLocal, engine, get_db
from .routers import ai, auth, community, exams, export, imports, practice, questions, stats, subjects, wrongbook
from .security import hash_password

_FRONTEND_DIST_CANDIDATES = (
    BASE_DIR.parent / "frontend" / "dist",
    BASE_DIR.parent / "前端" / "dist",
)
FRONTEND_DIST_DIR = next((p for p in _FRONTEND_DIST_CANDIDATES if p.is_dir()), _FRONTEND_DIST_CANDIDATES[0])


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
    """生命周期钩子：服务启动时自动建表并确保管理员存在。"""
    Base.metadata.create_all(bind=engine)
    with SessionLocal() as db:
        ensure_default_admin(db)
    yield


app = FastAPI(title=settings.app_name, version="1.0.0", lifespan=lifespan)

# 知识点：跨域（CORS）
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# 挂载全部业务 API 路由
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
    """健康检查：返回服务状态与核心数据表行数。"""
    counts = {
        table.__tablename__: db.scalar(select(func.count()).select_from(table))
        for table in (models.User, models.Subject, models.Question, models.StudyMaterial)
    }
    return {
        "status": "ok",
        "app": settings.app_name,
        "version": app.version,
        "spa_hosted": (FRONTEND_DIST_DIR / "index.html").exists(),
        "tables": counts,
    }


# ---------------- 交付期单端口静态托管前端（Vue SPA） ----------------
if (FRONTEND_DIST_DIR / "assets").is_dir():
    app.mount("/assets", StaticFiles(directory=FRONTEND_DIST_DIR / "assets"), name="assets")


@app.get("/{full_path:path}", include_in_schema=False)
def serve_spa(full_path: str):
    """托管编译后的 Vue 单页应用；未知 /api 路径仍严格返回 JSON 404。"""
    if full_path.startswith("api/") or full_path == "api":
        raise HTTPException(status_code=404, detail="API endpoint not found")

    index_file = FRONTEND_DIST_DIR / "index.html"
    if not index_file.exists():
        raise HTTPException(
            status_code=404,
            detail="前端尚未打包（frontend/dist 不存在）。开发请访问 http://localhost:5173 或先在 frontend 目录执行 npm run build。",
        )

    # 若请求的是 dist 根目录静态文件（如 favicon.svg），安全校验防路径穿越后直接返回
    if full_path:
        candidate = (FRONTEND_DIST_DIR / full_path).resolve()
        try:
            candidate.relative_to(FRONTEND_DIST_DIR.resolve())
            if candidate.is_file():
                return FileResponse(candidate)
        except ValueError:
            pass

    return FileResponse(index_file)
