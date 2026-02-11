from django.urls import path
from .auth_controller import login
from .seed_controller import seed_master_data
from .home_controller import home


urlpatterns = [
    #Seed Endpoint
    path("seed/master-data",seed_master_data,name="seed_master_data"),
    path("home/",home ,name="home"),
    # Login API
    path("auth/login/", login, name="login"),
]