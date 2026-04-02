from rest_framework import serializers
from pulse_app.model.client import Client


class ClientListSerializer(serializers.ModelSerializer):
    managed_by = serializers.SerializerMethodField()
    region = serializers.SerializerMethodField()
    industry = serializers.SerializerMethodField()
    project_count = serializers.IntegerField(read_only=True)

    class Meta:
        model = Client
        fields = [
            "id",
            "name",
            "industry",        
            "contact_email",   
            "contact_person",  
            "phone",           
            "locality",        
            "managed_by",
            "region",
            "project_count",
            "industry"
        ]

    def get_managed_by(self, obj):
        if obj.managed_by:
            return f"{obj.managed_by.first_name} {obj.managed_by.last_name}"
        return None

    def get_region(self, obj):
        if obj.region:
            return obj.region.name
        return None
    
    def get_industry(self, obj):
        if obj.industry:
            return obj.industry.name
        return None