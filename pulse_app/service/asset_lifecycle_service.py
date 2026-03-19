from pulse_app.model.asset_lifecycle import AssetLifecycle
def log_lifecycle(asset_item, stage, user):
    AssetLifecycle.objects.create(
        asset_item=asset_item,
        stage=stage,
        changed_by=user
    )