import os
from pathlib import Path
from dotenv import load_dotenv

BASE_DIR = Path(__file__).parent
load_dotenv(BASE_DIR / ".env")

# 数据库：优先用环境变量 DATABASE_URL（云端 PostgreSQL），否则本地 SQLite
_db_url = os.getenv("DATABASE_URL", "")
if _db_url:
    # Railway 注入的是 postgresql:// 开头，需要换成 asyncpg 驱动
    if _db_url.startswith("postgresql://"):
        _db_url = _db_url.replace("postgresql://", "postgresql+asyncpg://", 1)
    elif _db_url.startswith("postgres://"):
        _db_url = _db_url.replace("postgres://", "postgresql+asyncpg://", 1)
    DATABASE_URL = _db_url
else:
    DATABASE_URL = f"sqlite+aiosqlite:///{BASE_DIR}/quiz.db"

# JWT
SECRET_KEY = os.getenv("SECRET_KEY", "quiz-system-secret-key-2024-change-in-production")
ALGORITHM = "HS256"
ACCESS_TOKEN_EXPIRE_MINUTES = 60 * 24 * 7  # 7天

# 管理员默认账号
ADMIN_USERNAME = os.getenv("ADMIN_USERNAME", "admin")
ADMIN_PASSWORD = os.getenv("ADMIN_PASSWORD", "admin123")

# OpenAI / 兼容AI接口
OPENAI_API_KEY = os.getenv("OPENAI_API_KEY", "")
OPENAI_BASE_URL = os.getenv("OPENAI_BASE_URL", "https://api.openai.com/v1")
OPENAI_MODEL = os.getenv("OPENAI_MODEL", "gpt-4o")

# 上传文件（云端用 /tmp，本地用项目内 uploads/）
_upload_path = os.getenv("UPLOAD_DIR", "")
UPLOAD_DIR = Path(_upload_path) if _upload_path else BASE_DIR / "uploads"
UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
MAX_UPLOAD_SIZE = 50 * 1024 * 1024  # 50MB
ALLOWED_EXTENSIONS = {".pdf", ".docx", ".doc", ".txt", ".xlsx", ".xls"}

# 服务端口
PORT = int(os.getenv("PORT", "8000"))
HOST = os.getenv("HOST", "0.0.0.0")
