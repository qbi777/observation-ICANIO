print("LOADING pulse_app.views")

from rest_framework import generics, permissions
from pulse_app.model.client import Client
from pulse_app.serializers.client import ClientCreateSerializer

class ClientListCreateAPI(generics.ListCreateAPIView):
    queryset = Client.objects.filter(is_deleted=False)
    serializer_class = ClientCreateSerializer
    permission_classes = [permissions.AllowAny]
