"""
Asset, Configuration, and Assignment response codes.
Synchronised with response_messages.json
"""

class AssetCodes:
    class Success:
        ASSET_CREATED_SUCCESSFULLY        = "ASSET-001"
        ASSET_FETCHED_SUCCESSFULLY        = "ASSET-002"
        ASSET_LIST_FETCHED_SUCCESSFULLY   = "ASSET-003"
        ASSET_UPDATED_SUCCESSFULLY        = "ASSET-004"
        ASSET_DELETED_SUCCESSFULLY        = "ASSET-005"
    class NotFound:
        ASSET_NOT_FOUND                   = "ASSET-NOT-FOUND"
    class Validation:
        ASSET_VALIDATION_ERROR            = "ASSET-VALIDATION"
        ASSET_DUPLICATE                   = "ASSET-DUPLICATE"
        ASSET_UPDATE_FAILED               = "ASSET-UPDATE-FAILED"

class ConfigurationCodes:
    class Success:
        CONFIG_CREATED_SUCCESSFULLY        = "CONFIG-001"
        CONFIG_FETCHED_SUCCESSFULLY        = "CONFIG-002"
        CONFIG_LIST_FETCHED_SUCCESSFULLY   = "CONFIG-003"
        CONFIG_UPDATED_SUCCESSFULLY        = "CONFIG-004"
        CONFIG_DELETED_SUCCESSFULLY        = "CONFIG-005"
    class NotFound:
        CONFIG_NOT_FOUND                   = "CONFIG-NOT-FOUND"
    class Validation:
        CONFIG_VALIDATION_ERROR            = "CONFIG-VALIDATION"
        CONFIG_DUPLICATE                   = "CONFIG-DUPLICATE"
        CONFIG_UPDATE_FAILED               = "CONFIG-UPDATE-FAILED"

class AssigningCodes:
    class Success:
        ASSIGN_CREATED_SUCCESSFULLY        = "ASSIGN-001"
        ASSIGN_FETCHED_SUCCESSFULLY        = "ASSIGN-002"
        ASSIGN_LIST_FETCHED_SUCCESSFULLY   = "ASSIGN-003"
        ASSIGN_UPDATED_SUCCESSFULLY        = "ASSIGN-004"
        ASSIGN_DELETED_SUCCESSFULLY        = "ASSIGN-005"
    class NotFound:
        ASSIGN_NOT_FOUND                   = "ASSIGN-NOT-FOUND"
    class Validation:
        ASSIGN_VALIDATION_ERROR            = "ASSIGN-VALIDATION"
        ASSIGN_DUPLICATE                   = "ASSIGN-DUPLICATE"
        ASSIGN_UPDATE_FAILED               = "ASSIGN-UPDATE-FAILED"

class AssetItemCodes:
    class Success:
        ASSETITEM_CREATED_SUCCESSFULLY        = "ASSETITEM-001"
        ASSETITEM_FETCHED_SUCCESSFULLY        = "ASSETITEM-002"
        ASSETITEM_LIST_FETCHED_SUCCESSFULLY   = "ASSETITEM-003"
        ASSETITEM_UPDATED_SUCCESSFULLY        = "ASSETITEM-004"
        ASSETITEM_DELETED_SUCCESSFULLY        = "ASSETITEM-005"
        ASSETITEM_LIFECYCLE_FETCHED_SUCCESSFULLY = "ASSETITEM-006" 
    class NotFound:
        ASSETITEM_NOT_FOUND                   = "ASSETITEM-NOT-FOUND"
    class Validation:
        ASSETITEM_VALIDATION_ERROR            = "ASSETITEM-VALIDATION"
        ASSETITEM_DUPLICATE                   = "ASSETITEM-DUPLICATE"
        ASSETITEM_UPDATE_FAILED               = "ASSETITEM-UPDATE-FAILED"

class CategoryCodes:
    class Success:
        CATEGORY_CREATED_SUCCESSFULLY = "CATEGORY-001"
        CATEGORY_FETCHED_SUCCESSFULLY = "CATEGORY-002"
        CATEGORY_LIST_FETCHED_SUCCESSFULLY = "CATEGORY-003"
        CATEGORY_UPDATED_SUCCESSFULLY = "CATEGORY-004"
        CATEGORY_DELETED_SUCCESSFULLY = "CATEGORY-005"
