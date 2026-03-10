# pulse/urls.py
from django.contrib import admin
from django.urls import path, include
from django.conf import settings
from drf_spectacular.views import SpectacularAPIView, SpectacularSwaggerView, SpectacularRedocView

urlpatterns = [
    path("admin/", admin.site.urls),

    # Main API
    path(f"{settings.API_PREFIX}/", include("pulse_app.controller.base_controller")),

    # Swagger under same API prefix
    path(f"{settings.API_PREFIX}/schema/", SpectacularAPIView.as_view(), name="schema"),
    path(f"{settings.API_PREFIX}/schema/swagger-ui/", SpectacularSwaggerView.as_view(url_name="schema"), name="swagger-ui"),
    path(f"{settings.API_PREFIX}/schema/redoc/", SpectacularRedocView.as_view(url_name="schema"), name="redoc"),
]