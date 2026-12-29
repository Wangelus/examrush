"""全局配置。

知识点：配置与代码分离。
- 所有"可能因环境而变"的值（数据库路径、密钥、AI Key）都放这里统一管理；
- pydantic-settings 会自动按顺序读取：环境变量 > .env 文件 > 下面的默认值；
- 这样同一份代码，在你电脑、老师电脑上只需改 .env，不用改代码。
"""
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

# backend/ 目录的绝对路径，避免"从不同目录启动就找不到文件"的问题
BASE_DIR = Path(__file__).resolve().parent.parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=BASE_DIR / ".env", env_file_encoding="utf-8", extra="ignore")

    app_name: str = "ExamRush 期末冲刺刷题系统"
    # SQLite 数据库就是一个文件
    database_url: str = f"sqlite:///{(BASE_DIR / 'data' / 'examrush.db').as_posix()}"

    # JWT 签名密钥（HS256 建议至少 32 字节）：生产环境务必在 .env 中改成随机长字符串
    secret_key: str = "examrush-dev-secret-key-please-change-in-production"
    access_token_expire_minutes: int = 60 * 24

    # 允许跨域访问的前端地址（开发时 Vite 跑在 5173 端口）
    cors_origins: list[str] = ["http://localhost:5173", "http://127.0.0.1:5173"]

    # 初始管理员账号（首次启动自动创建）
    admin_username: str = "admin"
    admin_password: str = "admin123"

    # ---- AI（第⑤阶段使用，留空则 AI 功能自动禁用）----
    ai_api_key: str = ""
    ai_base_url: str = ""
    ai_vision_api_key: str = ""
    ai_registry_update_url: str = ""
    ai_daily_limit_per_user: int = 30


settings = Settings()
