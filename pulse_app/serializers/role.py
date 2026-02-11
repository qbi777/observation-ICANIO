from rest_framework import serializers
from pulse_app.model.role import Role

class RoleDropdownSerializer(serializers.ModelSerializer):
    class Meta:
        model = Role
        fields = ['id', 'name']
