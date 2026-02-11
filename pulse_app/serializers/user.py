from rest_framework import serializers
from pulse_app.model.user import User

class UserDropdownSerializer(serializers.ModelSerializer):
    class Meta:
        model = User
        fields = ['id', 'name']
