"""数据库连接。

知识点：ORM（对象关系映射）
- 不手写 SQL，而是用 Python 类表示表、用对象表示一行数据；
- SQLAlchemy 负责把 `db.add(User(...))` 翻译成 `INSERT INTO user ...`；
- 好处：换数据库（SQLite → MySQL）基本只需改 database_url。
"""
from collections.abc import Generator

from sqlalchemy import create_engine, event
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from .config import BASE_DIR, settings

(BASE_DIR / "data").mkdir(exist_ok=True)

# check_same_thread=False：SQLite 默认只允许创建它的线程使用，FastAPI 是多线程的，需要关掉这个限制
engine = create_engine(settings.database_url, connect_args={"check_same_thread": False})


@event.listens_for(engine, "connect")
def _enable_sqlite_foreign_keys(dbapi_conn, _):
    """SQLite 默认不检查外键，这里手动打开，保证数据完整性。"""
    cursor = dbapi_conn.cursor()
    cursor.execute("PRAGMA foreign_keys=ON")
    cursor.close()


SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False)


class Base(DeclarativeBase):
    """所有模型类的基类。"""


def get_db() -> Generator[Session, None, None]:
    """FastAPI 依赖：每个请求拿到一个独立的数据库会话，请求结束自动关闭。"""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
