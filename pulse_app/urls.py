# pulse_app/urls.py
from django.urls import path, include
from pulse_app.controller import base_controller

urlpatterns = [
    path("", include(base_controller.urlpatterns)),
]
