from django.urls import path
from .auth_controller import login

urlpatterns = [
    path("auth/login/", login, name="login"),
]