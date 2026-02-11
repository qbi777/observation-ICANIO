from django.urls import path
from .home_controller import home
from .seed_controller import seed_master_data
from .client_controller import create_client
from .region_controller import list_regions
from .managed_by_controller import list_managed_by
from .role_controller import list_roles


urlpatterns = [
        # Seed API endpoint
    path('clients/', create_client, name='client-create'),
    path("regions/dropdown/", list_regions, name="region-list"),
    path('delivery-manager/dropdown/',list_managed_by , name='managed-by-list'),
    path('roles/dropdown/', list_roles, name='role-list'),
    path("seed/master-data", seed_master_data, name="seed_master_data"),
    path("home/", home, name="home")
]
