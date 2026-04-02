"""
pulse_app/service/industry_service.py
 
CRUD business logic for Industry model.
No request/Response objects — returns plain dicts.
"""
import logging
 
from pulse_app.model.industry import Industry
from pulse_app.utils.exception_handler import AppException
 
logger = logging.getLogger(__name__)
 
 
# ── Error codes ───────────────────────────────────────────────
 
INDUSTRY_NOT_FOUND      = "INDUSTRY_NOT_FOUND"
INDUSTRY_ALREADY_EXISTS = "INDUSTRY_ALREADY_EXISTS"
 
 
# ── Create ────────────────────────────────────────────────────
 
def create_industry_service(name: str) -> dict:
    """Create a new industry. Raises if name already exists."""
    name = name.strip()
    if Industry.objects.filter(name__iexact=name, is_deleted=False).exists():
        raise AppException(INDUSTRY_ALREADY_EXISTS)
 
    industry = Industry.objects.create(name=name)
    logger.info("Industry created: id=%s name=%s", industry.id, industry.name)
    return {"id": str(industry.id), "name": industry.name}
 
 
# ── List / Dropdown ───────────────────────────────────────────
 
def get_industry_dropdown_service() -> list:
    """Return all active industries ordered alphabetically."""
    return list(
        Industry.objects.filter(is_deleted=False)
        .values("id", "name")
        .order_by("name")
    )
 
 
# ── Update ────────────────────────────────────────────────────
 
def update_industry_service(industry_id: str, name: str) -> dict:
    """Update industry name. Raises if not found or name clash."""
    industry = Industry.objects.filter(id=industry_id, is_deleted=False).first()
    if not industry:
        raise AppException(INDUSTRY_NOT_FOUND)
 
    name = name.strip()
    if (
        Industry.objects.filter(name__iexact=name, is_deleted=False)
        .exclude(id=industry_id)
        .exists()
    ):
        raise AppException(INDUSTRY_ALREADY_EXISTS)
 
    industry.name = name
    industry.save(update_fields=["name", "updated_at"])
    logger.info("Industry updated: id=%s name=%s", industry.id, industry.name)
    return {"id": str(industry.id), "name": industry.name}
 
 
# ── Delete ────────────────────────────────────────────────────
 
def delete_industry_service(industry_id: str) -> dict:
    """Soft-delete an industry."""
    industry = Industry.objects.filter(id=industry_id, is_deleted=False).first()
    if not industry:
        raise AppException(INDUSTRY_NOT_FOUND)
 
    industry.is_deleted = True
    industry.save(update_fields=["is_deleted", "updated_at"])
    logger.info("Industry deleted: id=%s", industry.id)
    return {"id": str(industry.id)}