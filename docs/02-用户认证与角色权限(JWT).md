# 第二课：用户认证（JWT）、密码加密与角色权限（RBAC）

本篇笔记对应阶段 ② 的代码，可直接作为课程设计报告第 2 章（非功能需求：安全性）、第 3 章（权限架构）和第 4 章（认证模块实现）的素材。

## 1. 为什么密码不能明文存在数据库里？

如果数据库里直接存 `123456`，一旦 `examrush.db` 文件泄露，所有人的密码就会暴露。

本项目在 `backend/app/security.py` 使用 **bcrypt 单向加盐哈希**：
- **单向**：只能从 `明文 → 哈希`，无法从哈希反推明文。
- **加盐（salt）**：每次加密都会混入一串随机盐值，哪怕两个同学都设了密码 `123456`，数据库里存的哈希字符串也完全不一样，防止彩虹表破解。
- **登录校验**：用户登录时，把输入的明文用同一份盐重新算一次，和库里的 `password_hash` 比对。

> 同时在 `schemas.py` 里，返回给前端的 `UserOut` 刻意不包含 `password_hash` 字段，避免敏感信息被误传。

## 2. 无状态登录：JWT（JSON Web Token）是怎么工作的？

HTTP 协议本身是"无状态"的——服务器默认记不住上一次请求是谁发的。前后端分离项目常用 **JWT** 解决身份识别：

```
1. 登录：前端提交 username + password → POST /api/auth/login
2. 签发：后端校验通过 → 用 SECRET_KEY 签发一串 JWT Token 返回前端
3. 保存：前端把 Token 存到 localStorage（刷新浏览器不会丢）
4. 携带：以后每次发请求，Axios 拦截器自动在请求头加上：
         Authorization: Bearer <token>
5. 验签：后端 FastAPI 依赖用 SECRET_KEY 验签、查有效期、查用户 → 放行或返回 401
```

JWT 由三段组成：`Header.Payload.Signature`
- `Payload` 里只放非敏感信息（用户 ID `sub`、角色 `role`、过期时间 `exp`）；
- `Signature` 是对前两段做的防篡改签名——如果有人在浏览器里偷偷把 `role` 从 `student` 改成 `admin`，因为没有服务端的 `SECRET_KEY`，验签会立刻报错 `401`。

## 3. 角色权限（RBAC）：为什么要前后端双重拦截？

系统有两个角色：`student`（学生）和 `admin`（管理员）。

| 防线 | 所在文件 | 作用 |
|---|---|---|
| 前端路由守卫 | `frontend/src/router/index.js` (`beforeEach`) | 优化体验：未登录跳 `/login`，学生隐藏并拦截 `/admin` |
| 后端依赖注入 | `backend/app/security.py` (`Depends(require_admin)`) | **真正的安全底线**：就算有人绕过网页直接用 Postman/curl 调 `/api/auth/users`，后端照样返回 `403 Forbidden` |

注册接口（`/api/auth/register`）也做了防越权处理：不管前端传什么，注册出来的角色强制固定为 `student`。

## 4. 本阶段你可以动手试什么？

1. **跑自动化测试**（5 条用例，使用独立临时数据库，不会污染你的开发库）：
   ```powershell
   cd examrush\backend
   .\.venv\Scripts\pytest -v
   ```
2. **用浏览器体验双角色**：
   - 先用右上角「登录 / 注册」注册一个学生账号，看看能不能访问 `/admin`（会被守卫拦截）；
   - 退出后点击登录页底部的「一键填入」用默认管理员 `admin / admin123` 登录，进入「管理后台 → 用户与角色管理」，试着给你刚注册的学生切换角色或启用/禁用。
3. **在 Swagger 文档里试 Token**：
   打开 `http://127.0.0.1:8000/docs` → 调 `/api/auth/login` 拿到 `access_token` → 点右上角 **Authorize** 粘贴进去 → 再调 `/api/auth/me` 和 `/api/auth/users`。
