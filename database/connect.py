"""远程数据库连接（默认 MySQL：117.72.199.2）。

凭证从项目根目录 .env 读取，勿把密码写进代码。
依赖：pip install PyMySQL
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from config.settings.env import env, load_env  # noqa: E402

load_env()


def db_settings() -> dict:
    return {
        "host": env("DB_HOST", "117.72.199.2"),
        "port": int(env("DB_PORT", "3306") or "3306"),
        "user": env("DB_USER", ""),
        "password": env("DB_PASSWORD", ""),
        "database": env("DB_NAME", "tianqing"),
        "charset": env("DB_CHARSET", "utf8mb4"),
        "connect_timeout": int(env("DB_CONNECT_TIMEOUT", "10") or "10"),
    }


def get_connection(*, database: str | None = None):
    """返回 pymysql 连接。database=None 时连到实例（建库用）。"""
    try:
        import pymysql
    except ImportError as e:
        raise SystemExit("请先安装：pip install PyMySQL") from e

    cfg = db_settings()
    if not cfg["user"]:
        raise SystemExit("请在 .env 中设置 DB_USER / DB_PASSWORD / DB_NAME")

    kwargs = {
        "host": cfg["host"],
        "port": cfg["port"],
        "user": cfg["user"],
        "password": cfg["password"],
        "charset": cfg["charset"],
        "connect_timeout": cfg["connect_timeout"],
        "autocommit": False,
        "cursorclass": pymysql.cursors.DictCursor,
    }
    if database is not None:
        kwargs["database"] = database
    elif cfg["database"]:
        kwargs["database"] = cfg["database"]
    return pymysql.connect(**kwargs)


def ping() -> dict:
    """测连通并返回 server 版本等信息。"""
    conn = get_connection()
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT VERSION() AS version, DATABASE() AS db, USER() AS user")
            row = cur.fetchone() or {}
        return {
            "ok": True,
            "host": db_settings()["host"],
            "port": db_settings()["port"],
            **row,
        }
    finally:
        conn.close()


if __name__ == "__main__":
    info = ping()
    print(
        f"连接成功 host={info['host']}:{info['port']} "
        f"db={info.get('db')} user={info.get('user')} version={info.get('version')}"
    )
