"""项目根路由。"""
from django.conf import settings
from django.conf.urls.static import static
from django.contrib import admin
from django.urls import include, path

urlpatterns = [
    path("admin/", admin.site.urls),
    path("", include("apps.core.urls")),
]

# 开发环境下由 Django 直接提供媒体文件（生产环境交给 Nginx）
if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)

admin.site.site_header = "天青后台管理"
admin.site.site_title = "天青"
admin.site.index_title = "管理面板"
