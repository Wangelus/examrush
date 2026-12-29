# ExamRush · 期末冲刺刷题系统

把散落在图片、Word、PDF、Markdown 里的期末复习资料，统一导入成结构化题库，并提供在线刷题、模拟考试、错题本、AI 出题与离线 HTML 刷题包导出。

> 《Web 应用系统开发》课程设计项目

## 技术栈

| 层 | 技术 |
|---|---|
| 前端 | Vue 3 · Vite · Element Plus · Pinia · Vue Router · ECharts |
| 后端 | FastAPI · SQLAlchemy · Pydantic · JWT |
| 数据库 | SQLite |
| AI | 多厂商适配网关（默认 DeepSeek，兼容 OpenAI / Anthropic / Gemini 协议） |

## 核心特性

- **双角色鉴权（RBAC）**：JWT + bcrypt 加盐哈希，学生/管理员双视角隔离（含全站总错题库伪号脱敏聚合）
- **多格式智能导入**：Word `.docx`（保留表格）、Markdown、TXT、文字版 PDF、Skill 单文件 `.html`（零 `eval` 安全解析）、图片/扫描 PDF（AI 视觉识题）
- **全流程刷题闭环**：顺序 / 随机 / 🔥 高频优先练习、倒计时模拟考试与主观题自评、艾宾浩斯遗忘曲线错题本
- **社区 Markdown 资料与众审**：5 维考纲域归档、SHA-256 防冗余去重、赞/踩/评论楼中楼众审、**2~10 份多班/跨层次聚合同频比对**
- **多厂商 AI 安全网关**：DeepSeek 默认优先自动识别、OpenAI 兼容 / Anthropic / Gemini 三协议适配、注册表 HTTPS 域名白名单热更新与一键回滚、配额审计、无 Key 降级与离线 Mock 演示
- **自主导出与 ECharts 看板**：一键导出整科 / 错题本 / 收藏夹 / 高频必考集为 100% 离线单文件 HTML 或 Markdown；4 维 ECharts 可视化图表

## 目录

```
examrush/
├── backend/    # FastAPI 后端
├── frontend/   # Vue 3 前端
└── docs/       # 设计文档与学习笔记
```

## 快速开始

> 开发中，完成后补充一键启动说明。

## 文档

- [技术方案](docs/技术方案.md)
