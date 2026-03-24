from rest_framework import serializers
from pulse_app.model.asset import Asset
from pulse_app.model.asset_configuration import Configuration
from pulse_app.model.asset_assigning import Assigning
from pulse_app.model.asset_item import AssetItem
from pulse_app.model.asset_lifecycle import AssetLifecycle
from pulse_app.model.asset_category import AssetCategory

class AssetCategorySerializer(serializers.ModelSerializer):
    class Meta:
        model = AssetCategory
        fields = '__all__'

class AssetSerializer(serializers.ModelSerializer):
    category = AssetCategorySerializer(read_only=True)
    category_id = serializers.PrimaryKeyRelatedField(queryset=AssetCategory.objects.all(), source='category', write_only=True)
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
