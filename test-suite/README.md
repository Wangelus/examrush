# ExamRush 独立自动化测试包（Test Suite）

本目录与网站业务源码（`backend/`、`frontend/`）完全分离，专门存放后端单元测试与端到端 API 集成测试，便于在 GitHub 仓库中清晰区分「网站代码」与「测试包」。

## 测试覆盖范围（共 24 项用例）

| 测试文件 | 覆盖模块 | 用例数 |
|---|---|---|
| `tests/test_health.py` | 健康检查、单端口 SPA 静态托管、API 404 隔离 | 2 |
| `tests/test_auth.py` | 默认管理员初始化、注册/登录、bcrypt 校验、JWT 验签、RBAC 403 拦截 | 4 |
| `tests/test_bank_and_import.py` | 科目/题目 CRUD、草稿可见性、文本/Word 规则导入、真实操作系统 27 题 docx 实测 | 3 |
| `tests/test_practice_exam_wrongbook.py` | 5 题型判分引擎、艾宾浩斯 5 阶段自动销项、收藏、模考自评、全站总错题库伪号脱敏 | 4 |
| `tests/test_ai_gateway.py` | Key 掩码与报错清洗、DeepSeek 优先自动探测、注册表 HTTPS 域名白名单与回滚、畸形 JSON 过滤、Mock 降级与配额审计 | 5 |
| `tests/test_export_skill_stats.py` | 离线 HTML 导出零 CDN & XSS 防护、往返再导入、真实 `9.html` 145 题抽取、学生/管理员统计 | 3 |
| `tests/test_community.py` | SHA-256 防冗余合并、赞踩众审精选流转、评论楼中楼、跨域警告、题目去重入库 | 2 |
| `tests/test_highfreq_multicompare_export.py` | 2~10 份多班/本专跨层次聚合比对、分考纲域高频重要度排序、`strict_scope` 隔离、学生自主导出 HTML/MD | 1 |

> 说明：所有测试通过 `tests/conftest.py` 使用独立临时 SQLite 数据库（`tmp_path`），运行完毕自动销毁，**绝不污染开发或演示数据库**。

## 运行方式

- **方式一（Windows 一键运行）**：直接双击 `run_tests.bat`。
- **方式二（命令行）**：在 `test-suite` 目录下运行：
  ```powershell
  ..\backend\.venv\Scripts\pytest -v
  ```
