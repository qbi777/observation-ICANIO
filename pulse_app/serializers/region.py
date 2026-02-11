# pulse_app/serializers/region.py
from rest_framework import serializers
from pulse_app.models import Region

class RegionSerializer(serializers.ModelSerializer):
    class Meta:
        model = Region
        fields = ['id', 'name']
