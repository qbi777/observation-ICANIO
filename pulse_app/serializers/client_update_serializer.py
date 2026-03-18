from rest_framework import serializers
from pulse_app.model.client import Client


class ClientUpdateSerializer(serializers.ModelSerializer):

    class Meta:
        model = Client
        fields = [
            'name',
            'contact_email',
            'contact_person',
            'phone',
            'locality',
            'industry',
            'region',
            'managed_by'  
        ]
        