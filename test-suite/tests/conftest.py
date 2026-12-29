"""pytest 公共夹具（Fixture）。

知识点：测试隔离
- 自动化测试绝不能往开发数据库里塞垃圾数据；
- 这里为每个测试函数创建一个独立的临时 SQLite 数据库，通过 FastAPI 的 dependency_overrides
  把路由里的 get_db 替换成测试库会话，测完自动销毁，保证测试可重复执行。
"""
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker

from app.database import Base, get_db
from app.main import app, ensure_default_admin


@pytest.fixture()
def client(tmp_path):
    db_file = tmp_path / "test.db"
    test_engine = create_engine(f"sqlite:///{db_file.as_posix()}", connect_args={"check_same_thread": False})

    @event.listens_for(test_engine, "connect")
    def _fk(dbapi_conn, _):
        cur = dbapi_conn.cursor()
        cur.execute("PRAGMA foreign_keys=ON")
        cur.close()

    TestingSession = sessionmaker(bind=test_engine, autoflush=False, autocommit=False)
    Base.metadata.create_all(bind=test_engine)

    with TestingSession() as db:
        ensure_default_admin(db)

    def override_get_db():
        db = TestingSession()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_get_db
    try:
        with TestClient(app) as c:
            yield c
    finally:
        app.dependency_overrides.clear()
        test_engine.dispose()
