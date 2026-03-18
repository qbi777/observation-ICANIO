from rest_framework import serializers
from pulse_app.model.asset import Asset, Configuration, AssetItem, Assigning,AssetLifecycle

class AssetSerializer(serializers.ModelSerializer):
    class Meta:
        model = Asset
        fields = '__all__'
class ConfigurationSerializer(serializers.ModelSerializer):
    class Meta:
        model = Configuration
        fields = '__all__'
class AssetLifecycleSerializer(serializers.ModelSerializer):
    class Meta:
        model = AssetLifecycle
        fields = ["stage", "changed_at", "changed_by"]
class AssetItemSerializer(serializers.ModelSerializer):
    lifecycle_history = AssetLifecycleSerializer(many=True, read_only=True)
    class Meta:
        model = AssetItem
        fields = '__all__'
class AssigningSerializer(serializers.ModelSerializer):
    class Meta:
        model = Assigning
        fields = '__all__'
