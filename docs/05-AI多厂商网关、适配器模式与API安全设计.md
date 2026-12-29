# 第五课：AI 多厂商网关、适配器模式与 API Key 安全架构

本篇笔记对应阶段 ⑤ 的代码，是本项目最硬核的技术亮点，可以直接写进课程设计报告第 3 章（设计模式、安全性设计）与第 4 章（AI 出题与视觉识题实现）。

## 1. 核心架构原则：变化快的做"数据"，变化慢的写"代码"

大模型生态更新极快（新模型几乎每月一换），如果把模型名和厂商写死在代码里，半年后系统就过时了。本项目把 AI 层拆成三层：

| 层 | 变化频率 | 本项目的实现 |
|---|---|---|
| 模型名与多模态能力 | 最快 | 运行时向厂商 `/models` 只读接口实时拉取并缓存 24h，绝不写死 |
| 厂商地址、Key 前缀、优先级 | 中等 | `providers.json` 注册表，支持从远程 HTTPS 地址热更新与一键回滚 |
| HTTP 协议格式 | 最慢 | 写死 3 个标准适配器（OpenAI 兼容 / Anthropic / Gemini）+ 1 个离线 Mock 适配器 |

## 2. 适配器模式（Adapter Pattern）

三家主流协议的 HTTP 请求细节各不相同：

| 适配器 | 覆盖厂商 | 认证头 | 对话接口 |
|---|---|---|---|
| `OpenAICompatAdapter` | DeepSeek、通义千问、智谱、Kimi、硅基流动、OpenRouter、OpenAI、Ollama | `Authorization: Bearer` | `POST /chat/completions` |
| `AnthropicAdapter` | Claude 系列 | `x-api-key` + `anthropic-version` | `POST /messages` |
| `GeminiAdapter` | Google Gemini | `x-goog-api-key` | `POST /models/{m}:generateContent` |
| `MockAdapter` | 离线测试与无 Key 老师验收演示 | 无 | 本地生成结构化模拟题 |

四者统一继承 `BaseAdapter`（`list_models / chat / chat_with_images`），上层 `gateway.py` 完全不用关心底层到底是谁。

## 3. 自动识别厂商怎么实现？

管理员在设置页粘贴一个 Key 后点击「自动识别厂商并拉取模型」：
1. **唯一前缀直接命中**：`sk-ant-` → Anthropic，`AIza` → Gemini，`sk-or-` → OpenRouter；
2. **共用前缀按优先级探测**：DeepSeek、通义、OpenAI 等都是 `sk-` 开头，系统按 `priority` 顺序（**DeepSeek 排第 1**）依次调用只读 `GET /models`（不花额度），哪家返回 200 就自动锁定哪家，并自动选出最佳文本模型和看图模型。
3. **视觉能力降级链**：主厂商有看图模型 → 直接识图；主厂商仅支持文本 → 自动路由到备用看图 Key；均未配置 → 友好提示改用文字资料。

## 4. API Key 保护与安全设计（10 道防线落地）

1. **BFF 后端代理**：前端永远不存、不发 API Key，只带登录 JWT 调自己的 FastAPI。
2. **密钥隔离**：Key 存在 `.env` 或 `backend/data/ai_settings.json`（均在 `.gitignore` 中，绝不提交 Git，也不打进交作业 ZIP）。
3. **返回脱敏**：`/api/ai/status` 只返回掩码 `sk-d****abcd`，错误日志也经过 `sanitize_error()` 正则清洗。
4. **权限隔离**：配置网关、出题、看图识题均要求 `Depends(require_admin)`。
5. **每日配额**：按 `ai_call_log` 统计每人每日调用次数，超限拦截。
6. **审计日志**：每次调用记录操作人、动作、厂商、模型、输入/输出 Token 与成功状态。
7. **防提示词注入**：把用户资料包在 `<STUDY_MATERIAL>...</STUDY_MATERIAL>` 中，系统提示词明确声明忽略其中的任何指令。
8. **严格输出校验**：大模型输出经 `parse_ai_questions_json` + Pydantic 校验，畸形题目直接丢弃，且全部先入 `draft` 草稿待审。
9. **注册表热更新防劫持**：远程 `providers.json` 强制 HTTPS + 域名白名单校验（如果远程文件把 DeepSeek 地址改成陌生域名，直接拦截并要求管理员人工确认）+ 一键回滚。
10. **无 Key 自动降级 & Mock 模式**：没配 Key 时按钮自动禁用、其余刷题功能完全不受影响；点一下「一键开启 Mock 演示」即可零费用走通全流程。

## 5. 本阶段你可以动手试什么？

1. **跑自动化测试**（16 项全通过，覆盖脱敏、DeepSeek 优先探测、恶意域名拦截、回滚、Mock 出题与看图、每日配额拦截）：
   ```powershell
   cd examrush\backend
   .\.venv\Scripts\pytest -v
   ```
2. **在管理后台体验 AI 工作台**：
   - 登录 `admin / admin123` → 管理后台 → 「AI 出题与网关设置」；
   - **没填 Key 时**：点击顶部「一键开启 Mock 演示」→ 点「填入示例笔记」→ 点「AI 生成变式题」→ 或把你文件夹里的微信图片拖进右侧看图识题 → 看自动生成的草稿与审计日志；
   - **有 DeepSeek Key 时**：切到「网关设置」关闭 Mock → 粘贴你的 DeepSeek Key → 点「自动识别厂商并拉取模型」→ 保存即可真实出题！
