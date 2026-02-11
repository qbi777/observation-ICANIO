from rest_framework import serializers


class SimpleDropdownSerializer(serializers.Serializer):
    id = serializers.UUIDField()
    name = serializers.CharField()
