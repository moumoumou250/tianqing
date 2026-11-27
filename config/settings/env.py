"""环境变量读取工具（零第三方依赖，替代 python-dotenv）。"""
import os
from pathlib import Path

# 项目根目录：config/settings/env.py -> config/settings -> config -> 根目录
BASE_DIR = Path(__file__).resolve().parent.parent.parent

_ENV_FILE = BASE_DIR / ".env"


def load_env(path: Path | None = None) -> None:
    """把 .env 里的键值对写入 os.environ（已存在的变量不覆盖）。"""
    env_path = path or _ENV_FILE
    if not env_path.exists():
        return
    for raw_line in env_path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        key = key.strip()
        value = value.strip().strip('"').strip("'")
        os.environ.setdefault(key, value)


def env(key: str, default: str | None = None) -> str | None:
    """读取字符串型环境变量。"""
    return os.environ.get(key, default)


def env_bool(key: str, default: bool = False) -> bool:
    """读取布尔型环境变量，支持 1/true/yes/on。"""
    value = os.environ.get(key)
    if value is None:
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}


def env_list(key: str, default: list[str] | None = None) -> list[str]:
    """读取逗号分隔的列表型环境变量。"""
    value = os.environ.get(key)
    if not value:
        return list(default or [])
    return [item.strip() for item in value.split(",") if item.strip()]
