"""离线 Mock 适配器（用于自动化测试 + 老师无 API Key 环境完整演示）。

知识点：优雅降级与可测试性
- 课设验收时老师电脑上没有你的 API Key，或者断网；
- 通过实现同一个 BaseAdapter 接口的 MockAdapter，在不花一分钱、不连外网的情况下，
  就能完整走通「AI 出题 → 结构化 JSON 校验 → 草稿入库 → 审核发布 → 审计日志」全链路！
"""
import json
import re

from .base import AIResponse, BaseAdapter, ImageInput, ModelInfo


class MockAdapter(BaseAdapter):
    def list_models(self) -> list[ModelInfo]:
        return [
            ModelInfo(id="mock-text-v1", supports_vision=False, input_modalities=["text"]),
            ModelInfo(id="mock-vision-v1", supports_vision=True, input_modalities=["text", "image"]),
        ]

    def chat(
        self,
        model: str,
        system_prompt: str,
        user_prompt: str,
        json_mode: bool = True,
    ) -> AIResponse:
        # 从用户提交的资料里提取一点关键词，生成贴合素材的模拟题
        m = re.search(r"<STUDY_MATERIAL>(.*?)</STUDY_MATERIAL>", user_prompt, re.S)
        material = (m.group(1).strip() if m else user_prompt).splitlines()
        topic = next((line.strip()[:28] for line in material if line.strip()), "核心知识点")

        count_m = re.search(r"生成\s*(\d+)\s*道", user_prompt)
        count = min(max(int(count_m.group(1)) if count_m else 3, 1), 10)

        templates = [
            {
                "type": "single",
                "stem": f"[Mock 演示] 围绕「{topic}」的核心机制，下列说法正确的是？",
                "options": [
                    "A. 仅在硬件层完成，与操作系统无关",
                    "B. 由系统通过核心数据结构与调度机制协同管理",
                    "C. 在任何情况下都不存在资源竞争",
                    "D. 会完全替代内存与外存层次结构",
                ],
                "answer": "B",
                "hint": "从该知识点的核心职责与资源管理目标入手排除绝对化表述。",
                "explanation": f"基于你提供的学习资料「{topic}」生成的演示单选题（当前处于离线 Mock 模式，配置真实 API Key 后将由大模型实时生成）。",
                "difficulty": 2,
            },
            {
                "type": "judge",
                "stem": f"[Mock 演示] 关于「{topic}」：在单处理机环境下，并发是指多个任务在同一时间间隔内交替推进。",
                "options": [],
                "answer": True,
                "hint": "区分「并发（同一时间间隔）」与「并行（同一时刻）」。",
                "explanation": "并发强调宏观上同一时间间隔内共同推进、微观上交替执行，说法正确。",
                "difficulty": 1,
            },
            {
                "type": "multi",
                "stem": f"[Mock 演示] 复习「{topic}」时，以下哪些属于常见重点考查维度？",
                "options": [
                    "A. 基本概念与核心定义",
                    "B. 关键算法或状态转换流程",
                    "C. 典型易错点与边界条件",
                    "D. 与本课程完全无关的历史逸闻",
                ],
                "answer": ["A", "B", "C"],
                "hint": "结合期末命题规律选择核心考点。",
                "explanation": "期末考试通常围绕定义、算法步骤与边界易错点命题，排除明显无关项 D。",
                "difficulty": 2,
            },
            {
                "type": "subjective",
                "stem": f"[Mock 演示] 请结合资料简述「{topic}」的作用及主要优化目标。",
                "options": [],
                "answer": "1. 提升系统资源利用率；2. 缓和速度不匹配或减少等待开销；3. 保证多任务执行的正确性与隔离性。",
                "hint": "分条作答，按采分点写出 2~3 个核心目的。",
                "explanation": "简答题建议按「定义 + 核心作用 + 典型场景」三段式作答以拿满采分点。",
                "difficulty": 3,
            },
        ]

        questions = [templates[i % len(templates)] for i in range(count)]
        payload = json.dumps({"questions": questions}, ensure_ascii=False)
        return AIResponse(content=payload, model=model or "mock-text-v1", prompt_tokens=120, completion_tokens=260)

    def chat_with_images(
        self,
        model: str,
        system_prompt: str,
        user_prompt: str,
        images: list[ImageInput],
        json_mode: bool = True,
    ) -> AIResponse:
        names = "、".join(img.filename for img in images) or "上传图片"
        questions = [
            {
                "type": "judge",
                "stem": f"[Mock 视觉识别 · {names}] 操作系统属于系统软件，而不是应用软件。",
                "options": [],
                "answer": True,
                "hint": "区分系统软件（OS、编译器）与应用软件。",
                "explanation": "当前为离线 Mock 视觉识别演示结果；填入支持看图的真实 API Key 后，将自动识别图片中的所有真实题目。",
                "difficulty": 1,
            },
            {
                "type": "subjective",
                "stem": f"[Mock 视觉识别 · {names}] 什么是缓冲技术？引入缓冲区的主要目的是什么？",
                "options": [],
                "answer": "在内存中设置缓冲区以缓和 CPU 与 I/O 设备速度不匹配；主要目的：缓和速度矛盾、减少 CPU 中断次数、提高 CPU 与 I/O 设备并行性。",
                "hint": "从 CPU 与 I/O 速度差、中断频率和并行度三个角度总结。",
                "explanation": "典型期末简答高频考点，注意完整答出三条目的。",
                "difficulty": 2,
            },
        ]
        payload = json.dumps({"questions": questions}, ensure_ascii=False)
        return AIResponse(content=payload, model=model or "mock-vision-v1", prompt_tokens=384 * max(1, len(images)), completion_tokens=220)
