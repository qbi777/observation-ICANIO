"""
pulse_app/controller/asset_controller.py

Thin HTTP layer: validate → call Service → return response.
"""

import logging
from django.shortcuts import get_object_or_404
from django.db import IntegrityError

from rest_framework.decorators import api_view
from pulse_app.serializers.asset_serializer import (
    AssetSerializer,
    ConfigurationSerializer,
    AssetItemSerializer,
    AssigningSerializer,
    AssetLifecycleSerializer,
    AssetCategorySerializer
)
from pulse_app.service.asset_service import AssetService
from pulse_app.service.asset_configuration_service import ConfigurationService
from pulse_app.service.asset_item_service import AssetItemService
from pulse_app.service.asset_assign_service import AssigningService
from pulse_app.model.asset_category import AssetCategory

from pulse_app.utils.exception_handler import (
    success_response,
    validation_error_response
)
from pulse_app.constants.asset_codes import (
    AssetCodes,
    ConfigurationCodes,
    AssigningCodes,
    AssetItemCodes,
    CategoryCodes
)
logger = logging.getLogger(__name__)

# ── Asset ─────────────────────────────────────────────

@api_view(["POST"])
def create_asset(request):
    serializer = AssetSerializer(data=request.data)
    if not serializer.is_valid():
        return validation_error_response(serializer.errors)
    logger.info("create_asset called")
    validated_data = serializer.validated_data
    if "created_by" not in validated_data:
        validated_data["created_by"] = "system"
    asset = AssetService.create_asset(validated_data)
    response_serializer = AssetSerializer(asset)
    return success_response(AssetCodes.Success.ASSET_CREATED_SUCCESSFULLY,data=response_serializer.data)

@api_view(["GET"])
def list_assets(request):
    logger.info("list_assets called")
    assets = AssetService.get_all_assets()
    serializer = AssetSerializer(assets, many=True)
    return success_response(AssetCodes.Success.ASSET_LIST_FETCHED_SUCCESSFULLY,data=serializer.data)

@api_view(["GET"])
def view_asset(request, asset_id):
    logger.info("view_asset called asset_id=%s", asset_id)
    asset = AssetService.get_asset_by_id(asset_id)
    serializer = AssetSerializer(asset)
    return success_response(AssetCodes.Success.ASSET_FETCHED_SUCCESSFULLY,data=serializer.data)

@api_view(["PUT"])
def update_asset(request, asset_id):
    serializer = AssetSerializer(data=request.data, partial=True)
    if not serializer.is_valid():
        return validation_error_response(serializer.errors)
    logger.info("update_asset called asset_id=%s", asset_id)
    asset = AssetService.update_asset(asset_id, serializer.validated_data)
    response_serializer = AssetSerializer(asset)
    return success_response(AssetCodes.Success.ASSET_UPDATED_SUCCESSFULLY,data=response_serializer.data)

@api_view(["DELETE"])
def delete_asset(request, asset_id):
    logger.info("delete_asset called asset_id=%s", asset_id)
    AssetService.delete_asset(asset_id)
    return success_response(AssetCodes.Success.ASSET_DELETED_SUCCESSFULLY)

# ── Configuration ─────────────────────────────────────────────

@api_view(["POST"])
def create_configuration(request):
    serializer = ConfigurationSerializer(data=request.data)
    if not serializer.is_valid():
        return validation_error_response(serializer.errors)
    logger.info("create_configuration called")
    validated_data = serializer.validated_data
    if "created_by" not in validated_data:
        validated_data["created_by"] = "system"
    config = ConfigurationService.create_configuration(validated_data)
    response_serializer = ConfigurationSerializer(config)
    return success_response(ConfigurationCodes.Success.CONFIG_CREATED_SUCCESSFULLY,data=response_serializer.data)

@api_view(["GET"])
def list_configurations(request):
    logger.info("list_configurations called")
    configs = ConfigurationService.get_configurations()
    serializer = ConfigurationSerializer(configs, many=True)
    return success_response(ConfigurationCodes.Success.CONFIG_LIST_FETCHED_SUCCESSFULLY,data=serializer.data)

@api_view(["GET"])
def view_configuration(request, config_id):
    logger.info("view_configuration called config_id=%s", config_id)
    config = ConfigurationService.get_configuration_by_id(config_id)
    serializer = ConfigurationSerializer(config)
    return success_response(ConfigurationCodes.Success.CONFIG_FETCHED_SUCCESSFULLY,data=serializer.data)

@api_view(["PUT"])
def update_configuration(request, config_id):
    serializer = ConfigurationSerializer(data=request.data, partial=True)
    if not serializer.is_valid():
        return validation_error_response(serializer.errors)
    logger.info("update_configuration called config_id=%s", config_id)
    config = ConfigurationService.update_configuration(config_id, serializer.validated_data)
    response_serializer = ConfigurationSerializer(config)
    return success_response(ConfigurationCodes.Success.CONFIG_UPDATED_SUCCESSFULLY,data=response_serializer.data)

@api_view(["DELETE"])
def delete_configuration(request, config_id):
    logger.info("delete_configuration called config_id=%s", config_id)
    ConfigurationService.delete_configuration(config_id)
    return success_response(ConfigurationCodes.Success.CONFIG_DELETED_SUCCESSFULLY)

# ── AssetItem ─────────────────────────────────────────────

@api_view(["GET"])
def list_asset_items(request):
    logger.info("list_asset_items called")
    items = AssetItemService.get_all_asset_items()
    serializer = AssetItemSerializer(items, many=True)
    return success_response(AssetItemCodes.Success.ASSETITEM_LIST_FETCHED_SUCCESSFULLY,data=serializer.data)

@api_view(["GET"])
def view_lifecycle_history(request, asset_item_id):
    item = AssetItemService.get_asset_item_by_id(asset_item_id)
    serializer = AssetLifecycleSerializer(item.lifecycle_history.all(), many=True)
    return success_response(AssetItemCodes.Success.ASSETITEM_LIFECYCLE_FETCHED_SUCCESSFULLY,data=serializer.data)

@api_view(["GET"])
def view_asset_item(request, asset_item_id):
    logger.info("view_asset_item called asset_item_id=%s", asset_item_id)
    item = AssetItemService.get_asset_item_by_id(asset_item_id)
    serializer = AssetItemSerializer(item)
    return success_response(AssetItemCodes.Success.ASSETITEM_FETCHED_SUCCESSFULLY,data=serializer.data)

@api_view(["PUT"])
def update_asset_item(request, asset_item_id):
    serializer = AssetItemSerializer(data=request.data, partial=True)
    if not serializer.is_valid():
        return validation_error_response(serializer.errors)
    logger.info("update_asset_item called asset_item_id=%s", asset_item_id)
    item = AssetItemService.update_asset_item(asset_item_id, serializer.validated_data)
    response_serializer = AssetItemSerializer(item)
    return success_response(AssetItemCodes.Success.ASSETITEM_UPDATED_SUCCESSFULLY,data=response_serializer.data)

@api_view(["DELETE"])
def delete_asset_item(request, asset_item_id):
    logger.info("delete_asset_item called asset_item_id=%s", asset_item_id)
    AssetItemService.delete_asset_item(asset_item_id)
    return success_response(AssetItemCodes.Success.ASSETITEM_DELETED_SUCCESSFULLY)

# ── Assigning ─────────────────────────────────────────────

@api_view(["POST"])
def assign_asset(request):
    serializer = AssigningSerializer(data=request.data)
    if not serializer.is_valid():
        return validation_error_response(serializer.errors)
    logger.info("assign_asset called")
    validated_data = serializer.validated_data
    if "created_by" not in validated_data:
        validated_data["created_by"] = "system"
    assignment = AssigningService.assign_asset(validated_data)
    response_serializer = AssigningSerializer(assignment)
    return success_response(AssigningCodes.Success.ASSIGN_CREATED_SUCCESSFULLY,data=response_serializer.data)

@api_view(["GET"])
def list_assignments(request):
    logger.info("list_assignments called")
    assignments = AssigningService.get_all_assignments()
    serializer = AssigningSerializer(assignments, many=True)
    return success_response(AssigningCodes.Success.ASSIGN_LIST_FETCHED_SUCCESSFULLY,data=serializer.data)

@api_view(["GET"])
def view_assignment(request, assignment_id):
    logger.info("view_assignment called assignment_id=%s", assignment_id)
    assignment = AssigningService.get_assignment_by_id(assignment_id)
    serializer = AssigningSerializer(assignment)
    return success_response(AssigningCodes.Success.ASSIGN_FETCHED_SUCCESSFULLY,data=serializer.data)

@api_view(["PUT"])
def update_assignment(request, assignment_id):
    serializer = AssigningSerializer(data=request.data, partial=True)
    if not serializer.is_valid():
        return validation_error_response(serializer.errors)
    logger.info("update_assignment called assignment_id=%s", assignment_id)
    assignment = AssigningService.update_assignment(assignment_id, serializer.validated_data)
    response_serializer = AssigningSerializer(assignment)
    return success_response(AssigningCodes.Success.ASSIGN_UPDATED_SUCCESSFULLY,data=response_serializer.data)

@api_view(["DELETE"])
def delete_assignment(request, assignment_id):
    logger.info("delete_assignment called assignment_id=%s", assignment_id)
    AssigningService.delete_assignment(assignment_id)
    return success_response(AssigningCodes.Success.ASSIGN_DELETED_SUCCESSFULLY)

# ── Category ─────────────────────────────────────────────

@api_view(["GET", "POST"])
def category_list_create(request, org_id):
    if request.method == "GET":
        categories = AssetCategory.objects.all()  
        serializer = AssetCategorySerializer(categories, many=True)
        return success_response(CategoryCodes.Success.CATEGORY_LIST_FETCHED_SUCCESSFULLY,data=serializer.data)
    elif request.method == "POST":
        serializer = AssetCategorySerializer(data=request.data)
        if not serializer.is_valid():
            return validation_error_response(serializer.errors)
        try:
            category = serializer.save()
            return success_response(CategoryCodes.Success.CATEGORY_CREATED_SUCCESSFULLY,data=AssetCategorySerializer(category).data)
        except IntegrityError:
            return validation_error_response({
                "code": "Category code already exists"
            })

@api_view(["GET", "PUT", "DELETE"])
def category_detail(request, org_id, category_id):
    category = get_object_or_404(AssetCategory, id=category_id)
    if request.method == "GET":
        serializer = AssetCategorySerializer(category)
        return success_response(CategoryCodes.Success.CATEGORY_FETCHED_SUCCESSFULLY, data=serializer.data)
    elif request.method == "PUT":
        serializer = AssetCategorySerializer(
            category,
            data=request.data,
            partial=True
        )
        if not serializer.is_valid():
            return validation_error_response(serializer.errors)
        try:
            serializer.save()
            return success_response(CategoryCodes.Success.CATEGORY_UPDATED_SUCCESSFULLY,data=serializer.data)
        except IntegrityError:
            return validation_error_response({
                "code": "Category code already exists"
            })
    elif request.method == "DELETE":
        category.delete()
        return success_response( CategoryCodes.Success.CATEGORY_DELETED_SUCCESSFULLY)