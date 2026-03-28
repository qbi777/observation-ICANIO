from pulse_app.model.asset import Asset
class AssetService:
    @staticmethod
    def create_asset(data):
        return Asset.objects.create(**data)
    @staticmethod
    def get_all_assets():
        return Asset.objects.all()
    @staticmethod
    def get_asset_by_id(asset_id):
        return Asset.objects.get(id=asset_id)
    @staticmethod
    def update_asset(asset_id, data):
        asset = Asset.objects.get(id=asset_id)
        for key, value in data.items():
            setattr(asset, key, value)
        asset.save()
        return asset
    @staticmethod
    def delete_asset(asset_id):
        Asset.objects.get(id=asset_id).delete()
