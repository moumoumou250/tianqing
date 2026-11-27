import json

from django.http import JsonResponse
from django.shortcuts import render
from django.utils.safestring import mark_safe
from django.views.decorators.http import require_GET

from .hexagram import load_hexagram_payload


def _json_for_script(data: dict) -> str:
    """嵌入 <script type=application/json>，转义 < 防注入。"""
    return mark_safe(
        json.dumps(data, ensure_ascii=False, separators=(",", ":")).replace("<", "\\u003c")
    )


@require_GET
def index(request):
    """首页。"""
    return render(request, "core/index.html", {"title": "天青"})


@require_GET
def health(request):
    """健康检查接口，供负载均衡 / 监控探活使用。"""
    return JsonResponse({"status": "ok"})


@require_GET
def hexagram_view(request, record_id: int):
    """六爻对照 + 判断表：实时读 gua_record / gua_record_yao。"""
    reading, chart = load_hexagram_payload(record_id)
    title = reading.get("label") or f"record {record_id}"
    return render(
        request,
        "hexagram_view.html",
        {
            "title": f"天青 · {title}",
            "reading_json": _json_for_script(reading),
            "chart_json": _json_for_script(chart),
        },
    )
