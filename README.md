# ExamRush · 期末冲刺刷题与社区众审系统

> 《Web 应用系统开发》期末课程设计项目｜Vue 3 + FastAPI + SQLite

把散落在 Word、PDF、图片、Markdown 与单文件讲义中的期末复习资料统一入库，提供分考纲域高频考点排序、在线刷题、模拟考试、艾宾浩斯错题闭环、社区 Markdown 众审与多班比对、多厂商 AI 辅助出题以及 100% 离线单文件刷题包导出。

---

## 一、快速运行（推荐 · 单端口一键启动）

> **环境要求**：仅需 **Python 3.10+**（项目已内置预编译前端产物 `frontend/dist` 与初始化数据库 `backend/data/examrush.db`，**无需安装 MySQL，也无需安装 Node.js**）。

1. 解压本项目压缩包；
2. 双击根目录下的 **`start.bat`**；
   - 首次运行会自动创建 Python 虚拟环境并安装 `backend/requirements.txt`（默认使用清华 PyPI 镜像加速）；
   - 启动后自动打开浏览器访问 **`http://127.0.0.1:8000`**。
3. 接口文档（Swagger UI）：`http://127.0.0.1:8000/docs`

### 内置演示账号

| 角色 | 用户名 | 密码 | 说明 |
|---|---|---|---|
| **系统管理员** | `admin` | `admin123` | 可进入管理后台、查看全站总错题库（伪号脱敏）、审核草稿与配置 AI 网关 |
| **学生 1** | `stu01` | `123456` | 已预置近 5 天刷题记录、2 场模考成绩、错题与收藏，登录即可体验统计看板 |
| **学生 2 / 3** | `stu02` / `stu03` | `123456` | 用于演示社区多班资料赞踩众审与全站错题聚合 |

> 如需重置演示数据库，在 `backend` 目录运行：
> ```powershell
> .\.venv\Scripts\python seed.py --reset
> ```

---

## 二、开发者模式（前后端热更新分离运行）

1. **启动后端**（端口 `8000`）：
   ```powershell
   cd backend
   python -m venv .venv
   .\.venv\Scripts\pip install -r requirements.txt -i https://pypi.tuna.tsinghua.edu.cn/simple
   .\.venv\Scripts\python seed.py
   .\.venv\Scripts\uvicorn app.main:app --reload
   ```
2. **新开终端启动前端**（端口 `5173`，已通过 Vite Proxy 转发 `/api` 至 `8000`）：
   ```powershell
   cd frontend
   npm install
   npm run dev
   ```
3. **运行独立测试包（24 项用例）**：
   - 双击 `test-suite/run_tests.bat`，或在 `test-suite` 目录下运行：
   ```powershell
   cd test-suite
   ..\backend\.venv\Scripts\pytest -v
   ```

---

## 三、AI 功能与 API Key 安全说明

- **无 Key 自动降级**：交付压缩包中**不包含任何真实 API Key**，所有非 AI 核心功能（刷题、模考、错题本、多格式导入、离线导出、社区众审、ECharts 看板）均可 100% 离线完整使用；
- **免费用演示**：登录管理员账号 → 「管理后台 → AI 出题与网关设置」→ 点击 **「一键开启 Mock 演示」**，即可零费用完整体验 AI 变式出题、图片视觉识题、草稿审核与审计日志；
- **接入真实大模型**：复制 `backend/.env.example` 为 `.env`，或直接在管理后台粘贴 DeepSeek / 通义千问 / 智谱 / Kimi / Claude / Gemini 的 API Key 并点击「自动识别厂商并拉取模型」。Key 仅保存在服务端受保护文件中，接口仅返回脱敏掩码（`sk-d****abcd`）。

---

## 四、技术栈与项目结构

| 层次 | 技术选型 |
|---|---|
| 前端表现层 | Vue 3 · Vite · Element Plus · Pinia · Vue Router · Axios · ECharts |
| 后端业务层 | FastAPI · SQLAlchemy 2 ORM · Pydantic · PyJWT · bcrypt · PyMuPDF · python-docx · httpx |
| 数据存储层 | SQLite（13 张规范化表，单文件交付） |
| 自动化测试 | pytest + FastAPI TestClient（独立临时库隔离） |

```text
examrush/
├── start.bat                  # Windows 一键启动脚本（单端口托管）
├── package_submission.ps1     # 生成与开发原版隔离的「老师验收版」目录与 ZIP
├── backend/                   # 网站后端源码（纯业务代码）
│   ├── app/
│   │   ├── main.py            # FastAPI 入口 + 单端口 Vue SPA 静态托管
│   │   ├── config.py          # 环境变量与配置中心
│   │   ├── database.py        # SQLite 引擎 + 外键约束 + 会话依赖
│   │   ├── models.py          # 13 张 SQLAlchemy ORM 数据表模型
│   │   ├── schemas.py         # Pydantic 请求校验与响应脱敏模式
│   │   ├── security.py        # bcrypt 加盐哈希 + JWT 鉴权 + RBAC 依赖
│   │   ├── routers/           # auth / subjects / questions / imports / practice / exams / wrongbook / ai / export / stats / community
│   │   └── services/          # parsers / grader / review / exporter / community / importance / ai
│   ├── seed.py                # 幂等演示数据初始化脚本
│   ├── .env.example           # 环境变量配置模板
│   └── requirements.txt       # Python 依赖清单
├── frontend/                  # 网站前端源码（Vue 3）
│   ├── src/                   # views / components / stores / router / api / utils
│   └── dist/                  # 预编译静态产物（交作业时打包，支持免 Node.js 运行）
├── test-suite/                # 独立自动化测试包（与网站业务源码清晰分离）
│   ├── tests/                 # 24 项单元与接口集成测试（独立临时库隔离）
│   ├── pytest.ini             # 测试配置
│   ├── run_tests.bat          # Windows 一键运行测试包
│   └── README.md              # 测试包覆盖矩阵与说明
└── docs/                      # 技术方案、需求池与 9 篇分阶段架构学习笔记
```

## 五、配套文档与学习笔记

- [技术方案](docs/技术方案.md) ｜ [需求池（Backlog）](docs/需求池(Backlog).md)
- [01-项目骨架与前后端联通](docs/01-项目骨架与前后端联通.md)
- [02-用户认证与角色权限(JWT)](docs/02-用户认证与角色权限(JWT).md)
- [03-题库CRUD与多格式规则导入流水线](docs/03-题库CRUD与多格式规则导入流水线.md)
- [04-刷题判分引擎、模拟考试与艾宾浩斯错题闭环](docs/04-刷题判分引擎、模拟考试与艾宾浩斯错题闭环.md)
- [05-AI多厂商网关、适配器模式与API安全设计](docs/05-AI多厂商网关、适配器模式与API安全设计.md)
- [06-Skill双向打通、离线刷题包与ECharts统计看板](docs/06-Skill双向打通、离线刷题包与ECharts统计看板.md)
- [07-社区Markdown资料库、两级防冗余与同考纲域比对](docs/07-社区Markdown资料库、两级防冗余与同考纲域比对.md)
- [08-多班聚合比对、分考纲域高频算法与学生自主导出](docs/08-多班聚合比对、分考纲域高频算法与学生自主导出.md)
