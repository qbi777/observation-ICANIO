import random
from rest_framework import serializers


class ProjectHubSerializer(serializers.Serializer):

    project_id = serializers.UUIDField()
    project_name = serializers.CharField()

    client_id = serializers.UUIDField()
    client_name = serializers.CharField()

    technical = serializers.FloatField()
    execution = serializers.FloatField()
    devops = serializers.FloatField()
    consolidated = serializers.FloatField()

    status = serializers.CharField()

    @staticmethod
    def generate_scores():
        technical = round(random.uniform(0, 5), 2)
        execution = round(random.uniform(0, 5), 2)
        devops = round(random.uniform(0, 5), 2)

        consolidated = round((technical + execution + devops) / 3, 2)

        return technical, execution, devops, consolidated
