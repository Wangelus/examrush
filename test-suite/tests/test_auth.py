"""认证与角色权限（RBAC）自动化测试。"""
from app.config import settings


def _auth_header(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def test_default_admin_login_and_me(client):
    resp = client.post(
        "/api/auth/login",
        json={"username": settings.admin_username, "password": settings.admin_password},
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["user"]["role"] == "admin"
    assert "password_hash" not in data["user"]

    me = client.get("/api/auth/me", headers=_auth_header(data["access_token"]))
    assert me.status_code == 200
    assert me.json()["username"] == settings.admin_username


def test_register_duplicate_and_wrong_password(client):
    # 1. 注册学生账号
    reg = client.post(
        "/api/auth/register",
        json={"username": "stu_01", "password": "password123", "nickname": "张同学"},
    )
    assert reg.status_code == 201
    assert reg.json()["user"]["role"] == "student"

    # 2. 重复用户名应拒绝
    dup = client.post(
        "/api/auth/register",
        json={"username": "stu_01", "password": "password123"},
    )
    assert dup.status_code == 400

    # 3. 密码错误应返回 401
    bad = client.post(
        "/api/auth/login",
        json={"username": "stu_01", "password": "wrong_password"},
    )
    assert bad.status_code == 401


def test_token_required_and_tampered_rejected(client):
    # 不带 Token 访问受保护接口
    assert client.get("/api/auth/me").status_code == 401
    # 篡改的 Token 必须被拒
    assert client.get("/api/auth/me", headers=_auth_header("fake.jwt.token")).status_code == 401


def test_rbac_student_cannot_access_admin_and_admin_can_manage(client):
    # 学生登录
    stu_token = client.post(
        "/api/auth/register",
        json={"username": "stu_rbac", "password": "password123"},
    ).json()["access_token"]
    stu_id = client.get("/api/auth/me", headers=_auth_header(stu_token)).json()["id"]

    # 学生访问管理员用户列表 → 403 Forbidden
    assert client.get("/api/auth/users", headers=_auth_header(stu_token)).status_code == 403

    # 管理员登录 → 200 OK
    admin_token = client.post(
        "/api/auth/login",
        json={"username": settings.admin_username, "password": settings.admin_password},
    ).json()["access_token"]
    users_resp = client.get("/api/auth/users", headers=_auth_header(admin_token))
    assert users_resp.status_code == 200
    assert len(users_resp.json()) >= 2

    # 管理员禁用学生账号 → 该学生再次访问应被 403 拦截
    disable = client.patch(
        f"/api/auth/users/{stu_id}",
        headers=_auth_header(admin_token),
        json={"is_active": False},
    )
    assert disable.status_code == 200
    assert disable.json()["is_active"] is False
    assert client.get("/api/auth/me", headers=_auth_header(stu_token)).status_code == 403
