"""
pulse_app/serializers/document_serializers.py

All serialization logic for SOW documents.
Used by document_controller.py (response shaping + request validation)
and referenced by s3_service.py (serialize_document_dict).

Rule:
  - s3_service  → calls serialize_document_dict()   (no request context)
  - controller  → calls enrich_doc_dict()            (adds can_manage, renames url)
  - controller  → uses DocumentResponseSerializer    (after upload/update — has instance)
"""
from rest_framework import serializers
from pulse_app.model.document import Document


# ── Request Serializers ───────────────────────────────────────────────────────

class DocumentUploadSerializer(serializers.Serializer):
    """
    Validate multipart/form-data text fields for upload endpoints.
    The actual file(s) are in request.FILES — validated separately in the controller.
    """
    change_note = serializers.CharField(required=False, allow_blank=True, allow_null=True)


class DocumentUpdateSerializer(serializers.Serializer):
    """
    Validate multipart/form-data text fields for the update (new version) endpoint.
    The actual file is in request.FILES — validated separately in the controller.
    """
    change_note = serializers.CharField(required=False, allow_blank=True, allow_null=True)


# ── Response Serializers (model instance → dict) ──────────────────────────────

class DocumentResponseSerializer(serializers.ModelSerializer):
    """
    Serialize a Document model instance for upload / update responses.
    Pass can_manage in context: DocumentResponseSerializer(doc, context={"can_manage": True})

    Shape:
    {
        "id":           "uuid",
        "doc_type":     "SOW",
        "file_name":    "contract.pdf",
        "download_url": "https://s3...presigned",
        "s3_key":       "Document/Client/.../abc_contract.pdf",
        "file_size":    204800,
        "content_type": "application/pdf",
        "category":     "client_document",
        "version":      1,
        "is_latest":    true,
        "change_note":  "Initial upload",
        "uploaded_by":  "uuid-string | null",
        "can_manage":   true,
        "created_at":   "2025-01-01T10:00:00",
        "updated_at":   "2025-01-01T10:00:00"
    }
    """
    doc_type     = serializers.SerializerMethodField()
    download_url = serializers.SerializerMethodField()
    uploaded_by  = serializers.SerializerMethodField()
    can_manage   = serializers.SerializerMethodField()

    class Meta:
        model  = Document
        fields = [
            "id",
            "doc_type",
            "file_name",
            "download_url",
            "s3_key",
            "file_size",
            "content_type",
            "category",
            "version",
            "is_latest",
            "change_note",
            "uploaded_by",
            "can_manage",
            "created_at",
            "updated_at",
        ]

    def get_doc_type(self, obj) -> str:
        return "SOW"

    def get_download_url(self, obj) -> str:
        return obj.s3_url or ""

    def get_uploaded_by(self, obj):
        return str(obj.uploaded_by_id) if obj.uploaded_by_id else None

    def get_can_manage(self, obj) -> bool:
        return self.context.get("can_manage", False)

    def to_representation(self, instance):
        data = super().to_representation(instance)
        data["id"] = str(instance.id)
        return data


class DocumentDownloadResponseSerializer(serializers.Serializer):
    """Response shape for GET /documents/<doc_id>/download."""
    id           = serializers.UUIDField()
    file_name    = serializers.CharField()
    download_url = serializers.CharField()
    version      = serializers.IntegerField()
    expires_in   = serializers.CharField()


class DocumentDeleteResponseSerializer(serializers.Serializer):
    """Response shape for DELETE /documents/<doc_id>/delete."""
    id = serializers.CharField()


# ── Service-layer plain dict helpers ──────────────────────────────────────────

def serialize_document_dict(doc: Document, url: str) -> dict:
    """
    Serialize a Document instance → plain dict.
    Called inside s3_service._refresh_and_serialize() where there is no
    request context, so a full DRF serializer is not appropriate here.

    The controller enriches this dict via enrich_doc_dict() before responding.
    """
    return {
        "id":           str(doc.id),
        "doc_type":     "SOW",
        "file_name":    doc.file_name,
        "url":          url,            # controller renames this → download_url
        "s3_key":       doc.s3_key,
        "file_size":    doc.file_size,
        "content_type": doc.content_type,
        "category":     doc.category,
        "version":      doc.version,
        "is_latest":    doc.is_latest,
        "change_note":  doc.change_note,
        "uploaded_by":  str(doc.uploaded_by_id) if doc.uploaded_by_id else None,
        "created_at":   doc.created_at.isoformat(),
        "updated_at":   doc.updated_at.isoformat(),
    }


def enrich_doc_dict(doc_dict: dict, can_manage: bool) -> dict:
    """
    Add controller-level fields to a doc dict returned by the service layer.

    - Stamps can_manage (role-based — only the controller knows this)
    - Renames url → download_url (consistent frontend key)
    - Ensures doc_type is present

    Call this in every controller before returning a list of docs.
    """
    doc_dict["can_manage"] = can_manage
    doc_dict["doc_type"]   = "SOW"

    if "url" in doc_dict and "download_url" not in doc_dict:
        doc_dict["download_url"] = doc_dict.pop("url")

    return doc_dict