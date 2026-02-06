from django.urls import path
from .home_controller import home

urlpatterns = [
    path("home/", home, name="home")
]
