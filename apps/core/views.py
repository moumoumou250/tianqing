from django.http import JsonResponse
from django.shortcuts import render
from django.views.decorators.http import require_GET


@require_GET
def index(request):
    """首页。"""
    return render(request, "core/index.html", {"title": "天青"})


@require_GET
def health(request):
    """健康检查接口，供负载均衡 / 监控探活使用。"""
    return JsonResponse({"status": "ok"})
