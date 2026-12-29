# 第三课：题库 CRUD、草稿审核机制与多格式规则导入流水线

本篇笔记对应阶段 ③ 的代码，可直接作为课程设计报告第 3 章（功能模块划分）与第 4 章（题库管理与资料导入核心实现）的素材。

## 1. 什么是 RESTful CRUD？

Web 管理系统最核心的操作就是 **CRUD（增 Create、查 Read、改 Update、删 Delete）**，本项目用标准 HTTP 动词表达意图：

| 操作 | HTTP 方法 + 路径 | 谁能调 |
|---|---|---|
| 查科目列表 | `GET /api/subjects` | 公开 |
| 新建科目 | `POST /api/subjects` | 仅管理员 |
| 修改科目 | `PUT /api/subjects/{id}` | 仅管理员 |
| 删除科目 | `DELETE /api/subjects/{id}` | 仅管理员 |
| 分页查题目 | `GET /api/questions?subject_id=1&status=draft&page=1` | 登录用户（学生仅见已发布） |
| 批量发布草稿 | `POST /api/questions/batch-publish` | 仅管理员 |

### 工程细节：避免 N+1 查询
`subjects.py` 需要显示每个科目的"已发布题数"和"草稿题数"。如果对 10 个科目循环执行 10 次 `SELECT COUNT(*)`，就是典型的 **N+1 查询** 性能坑。本项目用一次 `GROUP BY subject_id` 聚合查询一次性算出所有科目的数量。

## 2. 多格式资料导入流水线（为什么分层？）

文件上传和文本解析拆成两层，解耦清晰：

```
浏览器上传 .docx / .md / .txt / .pdf
  ↓ (multipart/form-data)
routers/imports.py（路由层：校验大小 ≤ 15MB、校验后缀、记录 ImportJob）
  ↓
services/parsers/（提取层：不同格式统一变成纯文本 + Markdown 表格）
  ├─ docx_parser.py  遍历 Word XML，保留段落与表格原始顺序
  ├─ pdf_parser.py   PyMuPDF 抽文字层；字符过少则自动识别为"扫描版 PDF"
  └─ .md / .txt      UTF-8 / GBK 自动解码
  ↓
services/parsers/rule_engine.py（状态机 + 正则拆题）
  识别：大题标题 → 题号 → 题干 → 选项(含同行多选项) → 【答案】 → 【解析】 → 【思路】
  ↓
写入 question 表（默认 status = "draft" 草稿）
  ↓
管理员在「题目管理与审核」核对/修改 → 一键发布 → 学生端可见
```

### 为什么导入后先存"草稿"而不直接发布？
文档排版千奇百怪（尤其之后接入 AI 抽题后），任何自动解析都不能保证 100% 完美。设计 **草稿 → 审核 → 发布** 状态机，既能防止脏数据污染学生刷题页，也是课程设计报告里"数据质量控制"的加分亮点。

## 3. 前端组件化拆分

管理后台功能变多后，不再把所有代码堆进一个 `AdminView.vue`，而是拆成 3 个职责单一的子组件：
- `SubjectManager.vue`：科目增删改查
- `QuestionManager.vue`：题目筛选、分页、抽屉编辑、批量审核发布
- `ImportCenter.vue`：文件拖拽上传、文本粘贴、结果预览、导入历史

父组件 `AdminView.vue` 只负责把 `subjects` 数据传下去（`props`），并响应子组件发出的事件（`emit`），比如在导入中心点「去审核并发布这些题目」，父组件立刻切换到题目管理 Tab 并自动按本次 `import_job_id` 筛选。

## 4. 本阶段你可以动手试什么？

1. **跑自动化测试**（8 项全通过，包含对你真实《操作系统单元测试复习整理.docx》的 27 题 100% 完整导入测试）：
   ```powershell
   cd examrush\backend
   .\.venv\Scripts\pytest -v
   ```
2. **亲自把你的 Word 真题导进系统**：
   - 登录 `admin / admin123` → 进入「管理后台」；
   - 在「题库（科目）管理」新建一个科目：`计算机操作系统`；
   - 切到「多格式资料导入」→ 把 `网页示例\操作系统单元测试复习整理.docx` 拖进去 → 点「开始规则解析并导入」；
   - 看到解析出 **27 题（单选 20 + 简答/计算 7）**，点「去审核并发布这些题目」→ 随便点开第 22 题看看 Markdown 表格是否完好 → 点「一键发布本次全部草稿」。
