import random
from rest_framework import serializers


class ProjectHubSerializer(serializers.Serializer):

    project_id = serializers.UUIDField()
    project_name = serializers.CharField()

    client_id = serializers.UUIDField(allow_null=True)
    client_name = serializers.CharField(allow_null=True)

    technical = serializers.FloatField()
    execution = serializers.FloatField()
    devops = serializers.FloatField()
    consolidated = serializers.FloatField()

    status_id = serializers.UUIDField(allow_null=True)
    status_name = serializers.CharField(allow_null=True)


