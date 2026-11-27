from django.urls import path

from . import views

app_name = "core"

urlpatterns = [
    path("", views.index, name="index"),
    path("health/", views.health, name="health"),
    path("gua/<int:record_id>/", views.hexagram_view, name="hexagram_view"),
]
