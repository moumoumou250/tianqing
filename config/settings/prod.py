"""生产环境配置。"""
from .base import *  # noqa: F401,F403
from .env import env_bool, env_list

DEBUG = False

# 必须在 .env 中配置真实域名，例如 DJANGO_ALLOWED_HOSTS=api.example.com,www.example.com
ALLOWED_HOSTS = env_list("DJANGO_ALLOWED_HOSTS", [])

CSRF_TRUSTED_ORIGINS = env_list("DJANGO_CSRF_TRUSTED_ORIGINS", [])

# ---------------------------------------------------------------------------
# 安全加固
# ---------------------------------------------------------------------------
SECURE_SSL_REDIRECT = env_bool("DJANGO_SECURE_SSL_REDIRECT", False)
SESSION_COOKIE_SECURE = env_bool("DJANGO_SECURE_COOKIES", False)
CSRF_COOKIE_SECURE = env_bool("DJANGO_SECURE_COOKIES", False)
SECURE_CONTENT_TYPE_NOSNIFF = True
SECURE_REFERRER_POLICY = "same-origin"
X_FRAME_OPTIONS = "DENY"

# 确认 HTTPS 稳定后再开启 HSTS（开启后浏览器会强制走 HTTPS）
SECURE_HSTS_SECONDS = int(env_bool("DJANGO_SECURE_HSTS", False)) * 31536000
SECURE_HSTS_INCLUDE_SUBDOMAINS = bool(SECURE_HSTS_SECONDS)
SECURE_HSTS_PRELOAD = False
