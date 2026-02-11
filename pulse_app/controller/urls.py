# pulse_app/controller/urls.py
from django.urls import path, include
from pulse_app.controller import base_controller
#from . import base_controller, home_controller

urlpatterns = [
    #path("base/", base_controller.base_view),
    #path("home/", home_controller.home_view),
    path("api/v1/", include(base_controller.urlpatterns)),
]

