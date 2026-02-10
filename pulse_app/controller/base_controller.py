from django.urls import path
from .home_controller import home
from .seed_controller import seed_master_data

urlpatterns = [
        # Seed API endpoint
    path("seed/master-data", seed_master_data, name="seed_master_data"),
    path("home/", home, name="home")
]
