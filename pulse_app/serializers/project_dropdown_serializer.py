from rest_framework import serializers
from pulse_app.model import Project


class ProjectDropdownSerializer(serializers.ModelSerializer):

    class Meta:
        model = Project
        fields = ["id", "name"]

from rest_framework import serializers

class SimpleDropdownSerializer(serializers.Serializer):
    id = serializers.UUIDField()
    name = serializers.CharField()
