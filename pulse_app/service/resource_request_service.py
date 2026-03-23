"""
pulse_app/service/resource_request_service.py

All business logic for the resource allocation request feature.
Controllers validate input via serializers and pass serializer.validated_data here.
This service owns all DB writes, email dispatch, and output dict construction.

Rules:
  - Never call success_response() or validation_error_response() here.
  - Raise AppException on any domain error.
  - Return plain dicts or querysets — never Response objects.
  - All email tasks are dispatched via Celery .delay() AFTER the DB commit.
"""
import logging
from datetime import datetime
from decimal import Decimal

from django.db import transaction
from django.db.models import Q
from django.shortcuts import get_object_or_404
from django.utils import timezone

from pulse_app.model.resource_allocation_request import ResourceAllocationRequest
from pulse_app.model.resource_allocation_request_email_log import ResourceAllocationRequestEmailLog
from pulse_app.model.user import User
from pulse_app.model.project import Project
from pulse_app.service.organisation_service import validate_org
from pulse_app.utils.exception_handler import AppException
from pulse_app.constants.rr_codes import RRCodes

logger = logging.getLogger(__name__)


# ── Shared output builder ─────────────────────────────────────────────────────

def _serialize_request(req):
    """
    Builds a consistent response dict for a single ResourceAllocationRequest.
    Called by create, approve/reject, and list responses.
    """
    def _user(u):
        if not u:
            return None
        return {
            "id":          str(u.id),
            "name":        f"{u.first_name} {u.last_name}".strip(),
            "employee_id": _employee_id(u),
        }

    designation = None
    if req.designation_id:   # safe null check — avoids RelatedObjectDoesNotExist
        try:
            designation = {"id": str(req.designation.id), "name": req.designation.name}
        except Exception:
            designation = None

    project = req.project
    # Use client_id to guard — project.client raises RelatedObjectDoesNotExist if null
    client  = project.client if (project and project.client_id) else None

    return {
        "id":               str(req.id),
        "status":           req.status,
        "message":          req.message,
        "rejection_reason": req.rejection_reason,
        "created_at":       req.created_at.isoformat(),
        "updated_at":       req.updated_at.isoformat(),
        "project": {
            "id":         str(project.id),
            "name":       project.name,
            "start_date": str(project.start_date) if project.start_date else None,
            "end_date":   str(project.end_date)   if project.end_date   else None,
            "client":     {"id": str(client.id), "name": client.name} if client else None,
        } if project else None,
        "requested_by":  _user(req.requested_by),
        "requested_to":  _user(req.requested_to),
        "employee": {
            "id":          str(req.employee.id),
            "name":        f"{req.employee.first_name} {req.employee.last_name}".strip(),
            "employee_id": _employee_id(req.employee),
            "designation":           _designation_name(req.employee),
            "allocation_percentage": _allocation_pct(req.employee),
        } if req.employee else None,
        "designation": designation,
    }


def _build_email_context(req, organisation_name, frontend_url):
    """
    Builds the full context dict passed to all email templates.
    Resolves every field that any template might need so templates
    never need to do logic — they just render.
    """
    project = req.project
    # Use client_id to guard — project.client raises RelatedObjectDoesNotExist if null
    client  = project.client if (project and project.client_id) else None

    return {
        # Organisation
        "organisation_name": organisation_name,
        "frontend_url":      frontend_url,

        # People
        "requesting_dm_name": f"{req.requested_by.first_name} {req.requested_by.last_name}".strip(),
        "receiving_dm_name":  f"{req.requested_to.first_name} {req.requested_to.last_name}".strip(),
        "employee_name":      f"{req.employee.first_name} {req.employee.last_name}".strip(),
        "employee_id":        _employee_id(req.employee),
        "employee_designation":           _designation_name(req.employee) or "—",
        "employee_allocation_percentage": _allocation_pct(req.employee),

        # Project
        "project_name":       project.name if project else "—",
        "client_name":        client.name  if client  else "—",
        "project_start_date": str(project.start_date) if project and project.start_date else "—",
        "project_end_date":   str(project.end_date)   if project and project.end_date   else "—",

        # Skill context — use designation_id to check nullability safely.
        # Accessing req.designation directly on a null FK raises RelatedObjectDoesNotExist.
        "designation_requested": (
            req.designation.name if req.designation_id else None
        ),

        # Message
        "message": req.message or "",

        # Dates
        "request_date":  req.created_at.strftime("%d %b %Y"),
        "approved_date": timezone.now().strftime("%d %b %Y"),
        "rejected_date": timezone.now().strftime("%d %b %Y"),
        "allocation_date": timezone.now().strftime("%d %b %Y"),

        # Rejection
        "rejection_reason": req.rejection_reason or "",

        # DM-01 own allocation flag
        "allocated_by_own_dm": False,
        "allocated_by_name":   "",
    }


def _send_email(req, notification_type, recipient, context):
    """
    Dispatches a Celery email task and writes an audit log row.
    If Celery/Redis is unavailable, falls back to direct synchronous SMTP
    so emails are never silently dropped in development.
    """
    try:
        from pulse_app.tasks import send_resource_request_email_task
        send_resource_request_email_task.delay(
            notification_type=notification_type,
            request_id=str(req.id),
            recipient_id=str(recipient.id),
            context_override=context,
        )
        logger.info(
            "_send_email queued type=%s request=%s recipient=%s",
            notification_type, req.id, recipient.id,
        )
    except Exception as exc:
        logger.warning(
            "_send_email Celery unavailable (type=%s request=%s) — "
            "falling back to direct SMTP: %s",
            notification_type, req.id, exc,
        )
        _send_direct_smtp(recipient, notification_type, context)


def _send_email_with_fallback(recipient, template_name, context, subject, log_prefix=""):
    """
    Tries Celery async first. Falls back to direct synchronous SMTP
    if Redis/Celery is unavailable. Used for non-request emails
    (e.g. DM-01 direct allocation where there is no request record).
    """
    try:
        from pulse_app.tasks import send_direct_allocation_email_task
        send_direct_allocation_email_task.delay(
            recipient_id=str(recipient.id),
            context=context,
        )
        logger.info(
            "_send_email_with_fallback queued to=%s", recipient.email
        )
    except Exception as exc:
        logger.warning(
            "%s Celery unavailable — falling back to direct SMTP for %s: %s",
            log_prefix, recipient.email, exc,
        )
        _send_direct_smtp_raw(recipient.email, subject, template_name, context)


def _send_direct_smtp(recipient, notification_type, context):
    """
    Sends email synchronously via Django send_mail.
    Called as Celery fallback — keeps the main API response fast
    by being called from within the existing try/except.
    """
    from django.core.mail import send_mail
    from django.template.loader import render_to_string
    from django.conf import settings

    TEMPLATE_MAP = {
        "request_sent": "resource_request_sent.html",
        "approved":     "resource_request_approved.html",
        "rejected":     "resource_request_rejected.html",
        "allocated":    "resource_request_allocated.html",
    }
    SUBJECT_MAP = {
        "request_sent": "Resource Request from {requesting_dm_name}",
        "approved":     "Your Resource Request Has Been Approved — {project_name}",
        "rejected":     "Your Resource Request Has Been Rejected",
        "allocated":    "You Have Been Allocated to {project_name}",
    }
    try:
        template = TEMPLATE_MAP.get(notification_type, "resource_request_sent.html")
        subject  = SUBJECT_MAP.get(notification_type, "Notification from Pulse").format(**context)
        html     = render_to_string(template, context)
        send_mail(
            subject=subject,
            message="Please view this email in an HTML-compatible client.",
            from_email=settings.EMAIL_HOST_USER,
            recipient_list=[recipient.email],
            html_message=html,
        )
        logger.info("_send_direct_smtp sent type=%s to=%s", notification_type, recipient.email)
    except Exception as smtp_exc:
        logger.exception(
            "_send_direct_smtp also failed type=%s to=%s: %s",
            notification_type, recipient.email, smtp_exc,
        )


def _send_direct_smtp_raw(email, subject, template_name, context):
    """Direct SMTP send for non-request emails (no notification_type lookup needed)."""
    from django.core.mail import send_mail
    from django.template.loader import render_to_string
    from django.conf import settings
    try:
        html = render_to_string(template_name, context)
        send_mail(
            subject=subject,
            message="Please view this email in an HTML-compatible client.",
            from_email=settings.EMAIL_HOST_USER,
            recipient_list=[email],
            html_message=html,
        )
        logger.info("_send_direct_smtp_raw sent to=%s", email)
    except Exception as smtp_exc:
        logger.exception(
            "_send_direct_smtp_raw failed to=%s: %s", email, smtp_exc,
        )


# ── Employee listing ──────────────────────────────────────────────────────────
def _profile(user):
    """
    Safely returns the first PersonalProfile for a User.

    PersonalProfile has a FK → User (not a OneToOne), so accessing
    user.personal_profile returns a RelatedManager, not an instance.
    We must call .first() on the manager to get the actual object.

    For list endpoints, always use _build_profile_map() instead of
    calling this per-user to avoid N+1 queries.
    """
    mgr = getattr(user, "personal_profile", None)
    if mgr is None:
        return None
    # If it's already a model instance (e.g. passed directly), return it
    if hasattr(mgr, "allocation_percentage"):
        return mgr
    # It's a RelatedManager — call first()
    try:
        return mgr.first()
    except Exception:
        return None


def _build_profile_map(user_ids):
    """
    Fetches all PersonalProfile rows for the given user IDs in ONE query
    and returns a dict keyed by user_id (UUID string).

    Use this for list endpoints instead of calling _profile() per-user,
    which would cause N+1 queries.
    """
    from pulse_app.model.personal_profile import PersonalProfile
    profiles = PersonalProfile.objects.filter(
        user_id__in=user_ids
    )  # designation removed — nullable FK causes INNER JOIN that drops rows
    return {str(p.user_id): p for p in profiles}


def _employee_id(user, profile=None):
    """employee_id lives on PersonalProfile, not on User directly."""
    p = profile if profile is not None else _profile(user)
    if p and hasattr(p, "employee_id") and p.employee_id:
        return p.employee_id
    return ""


def _designation_name(user, profile=None):
    """Designation lives on PersonalProfile.designation FK."""
    p = profile if profile is not None else _profile(user)
    # Use designation_id guard — p.designation raises RelatedObjectDoesNotExist if null
    if p and getattr(p, "designation_id", None):
        try:
            return p.designation.name
        except Exception:
            return None
    return None


def _allocation_pct(user, profile=None):
    """allocation_percentage lives on PersonalProfile. Returns 0.0 if no profile."""
    p = profile if profile is not None else _profile(user)
    if p and hasattr(p, "allocation_percentage") and p.allocation_percentage is not None:
        return float(p.allocation_percentage)
    return 0.0


class ResourceRequestService:

    @staticmethod
    def list_employees(org_id, filters: dict):
        """
        Returns all active employees in the org with DM, role, designation,
        allocation_percentage, and derived is_available.
        Supports filters: dm_id, role, designation, available_only, search, page, page_size.
        """
        validate_org(org_id)

        # User model FK fields: organization, role, reporting_to (= their DM)
        # personal_profile is a reverse FK (not OneToOne) — accessing it via
        # user.personal_profile returns a RelatedManager, not an instance.
        # We fetch all profiles in one separate query using _build_profile_map().
        qs = User.objects.filter(
            organization_id=org_id,
            is_deleted=False,
            is_active=True,
        ).select_related(
            "role",
            "reporting_to",    # reporting_to IS the DM relationship
        )

        dm_id          = filters.get("dm_id")
        role           = filters.get("role")
        designation    = filters.get("designation")
        available_only = filters.get("available_only")
        search         = filters.get("search")

        if dm_id:
            qs = qs.filter(reporting_to_id=dm_id)   # reporting_to is the DM FK
        if role:
            qs = qs.filter(role__name__icontains=role)
        if designation:
            qs = qs.filter(personal_profile__designation__name__icontains=designation)
        if available_only in (True, "true", "1"):
            qs = qs.filter(personal_profile__allocation_percentage__lt=100)
        if search:
            qs = qs.filter(
                Q(first_name__icontains=search)
                | Q(last_name__icontains=search)
                | Q(personal_profile__employee_id__icontains=search)
            )

        page      = int(filters.get("page", 1))
        page_size = int(filters.get("page_size", 20))
        total     = qs.count()
        start     = (page - 1) * page_size
        users     = list(qs[start:start + page_size])

        # Fetch all PersonalProfile rows for this page in ONE query — no N+1
        profile_map = _build_profile_map([str(u.id) for u in users])

        results = []
        for u in users:
            dm      = u.reporting_to        # reporting_to FK = the employee's DM
            profile = profile_map.get(str(u.id))   # PersonalProfile or None
            alloc   = _allocation_pct(u, profile)
            results.append({
                "id":                    str(u.id),
                "employee_id":           _employee_id(u, profile),
                "name":                  f"{u.first_name} {u.last_name}".strip(),
                "role":                  u.role.name if u.role else None,
                "designation":           _designation_name(u, profile),
                "delivery_manager": {
                    "id":   str(dm.id),
                    "name": f"{dm.first_name} {dm.last_name}".strip(),
                } if dm else None,
                "allocation_percentage": alloc,
                "is_available":          alloc < 100,
            })

        import math
        return {
            "pagination": {
                "page":          page,
                "page_size":     page_size,
                "total_records": total,
                "total_pages":   math.ceil(total / page_size) if page_size else 1,
            },
            "results": results,
        }

    # ── DM team view ──────────────────────────────────────────────────────────

    @staticmethod
    def get_dm_team(org_id, dm_id):
        """
        Returns employees under a specific DM with availability and current projects.
        """
        validate_org(org_id)

        dm = User.objects.filter(
            id=dm_id, organization_id=org_id, is_deleted=False
        ).first()
        if not dm:
            raise AppException(RRCodes.NotFound.DM_NOT_FOUND)

        employees = list(User.objects.filter(
            reporting_to=dm,             # reporting_to IS the DM relationship
            organization_id=org_id,
            is_deleted=False,
            is_active=True,
        ).select_related("role"))

        # Fetch all PersonalProfile rows for these employees in ONE query
        dm_profile_map = _build_profile_map([str(u.id) for u in employees])

        results = []
        for u in employees:
            profile = dm_profile_map.get(str(u.id))
            # Current active projects for this employee
            from pulse_app.model.project_assignment import ProjectAssignment
            current_projects = list(
                ProjectAssignment.objects.filter(
                    user=u, is_active=True
                ).select_related("project").values_list("project__name", flat=True)
            )
            alloc = _allocation_pct(u, profile)
            results.append({
                "id":                    str(u.id),
                "employee_id":           _employee_id(u, profile),
                "name":                  f"{u.first_name} {u.last_name}".strip(),
                "role":                  u.role.name if u.role else None,
                "designation":           _designation_name(u, profile),
                "allocation_percentage": alloc,
                "is_available":          alloc < 100,
                "current_projects":      current_projects,
            })

        return {
            "dm": {
                "id":   str(dm.id),
                "name": f"{dm.first_name} {dm.last_name}".strip(),
            },
            "employees": results,
        }

    # ── Create request ────────────────────────────────────────────────────────

    @staticmethod
    def create(org_id, data: dict, requesting_user):
        """
        Raises a new resource request from requesting_user to another DM.
        Fires request_sent email to the receiving DM via Celery.
        """
        validate_org(org_id)

        project_id      = data["project_id"]
        requested_to_id = data["requested_to_id"]
        employee_id     = data["employee_id"]
        designation_id  = data.get("designation_id")
        message         = data.get("message") or None

        # Resolve project
        project = Project.objects.filter(
            id=project_id, organization_id=org_id, is_deleted=False
        ).select_related("client").first()
        if not project:
            raise AppException(RRCodes.NotFound.PROJECT_NOT_FOUND)

        # Resolve receiving DM — must exist and not be the requesting user
        receiving_dm = User.objects.filter(
            id=requested_to_id, organization_id=org_id, is_deleted=False
        ).first()
        if not receiving_dm:
            raise AppException(RRCodes.NotFound.DM_NOT_FOUND)
        if str(receiving_dm.id) == str(requesting_user.id):
            raise AppException(RRCodes.Validation.CANNOT_REQUEST_OWN_TEAM)

        # Resolve employee — must exist in the org and be active.
        # We intentionally do NOT filter by reporting_to=receiving_dm because
        # reporting_to may not be set in the DB for seeded/created users.
        # Instead we validate that the employee is NOT the requesting user
        # and NOT the receiving DM — that is sufficient business validation.
        employee = User.objects.filter(
            id=employee_id,
            organization_id=org_id,
            is_deleted=False,
            is_active=True,
        ).select_related("role").first()
        if not employee:
            raise AppException(RRCodes.NotFound.EMPLOYEE_NOT_FOUND)

        # Cannot request yourself
        if str(employee.id) == str(requesting_user.id):
            raise AppException(RRCodes.Validation.CANNOT_REQUEST_OWN_TEAM)

        # Cannot request the receiving DM themselves
        if str(employee.id) == str(receiving_dm.id):
            raise AppException(RRCodes.Validation.CANNOT_REQUEST_OWN_TEAM)

        # Duplicate check — no open pending request for same employee+project
        duplicate = ResourceAllocationRequest.objects.filter(
            employee=employee,
            project=project,
            status=ResourceAllocationRequest.STATUS_PENDING,
            is_deleted=False,
        ).first()
        if duplicate:
            raise AppException(RRCodes.Validation.DUPLICATE_REQUEST)

        # Optional designation — stored for context if provided.
        # designation_id is entirely optional. If not provided or not resolvable,
        # the request is created without it — never block the request over this.
        designation = None
        if designation_id:
            try:
                from django.apps import apps
                # Try known model names — the Python class may differ from the FK string
                for _model_name in ("Designation", "DesignationRole", "DesignationRoles"):
                    try:
                        _M = apps.get_model("pulse_app", _model_name)
                        designation = _M.objects.filter(id=designation_id).first()
                        if designation is not None:
                            break
                    except LookupError:
                        continue
                if designation is None:
                    logger.warning(
                        "create: designation_id=%s not resolved — "
                        "continuing without designation", designation_id
                    )
            except Exception as _exc:
                logger.warning(
                    "create: designation lookup failed (%s) — "
                    "continuing without designation", _exc
                )
            # Never raise INVALID_PAYLOAD for designation — it is optional context only

        with transaction.atomic():
            req = ResourceAllocationRequest.objects.create(
                org_id=org_id,
                project=project,
                requested_by=requesting_user,
                requested_to=receiving_dm,
                employee=employee,
                designation=designation,
                message=message,
                status=ResourceAllocationRequest.STATUS_PENDING,
                created_by=requesting_user,
                updated_by=requesting_user,
            )

        logger.info(
            "ResourceRequestService.create id=%s by=%s to=%s employee=%s",
            req.id, requesting_user.id, receiving_dm.id, employee.id,
        )

        # Reload with relations for email context.
        # Use filter().first() instead of .get() — a select_related join on a
        # nullable FK (e.g. project.client when client is NULL) becomes an
        # INNER JOIN that drops the row, making .get() raise DoesNotExist.
        req_id = req.id   # save before reassignment
        req = ResourceAllocationRequest.objects.select_related(
            "project",      # non-null FK
            "requested_by", # non-null FK
            "requested_to", # non-null FK
            "employee",     # non-null FK
        ).filter(id=req_id).first()
        if not req:
            logger.error("create reload failed for id=%s", req_id)
            return {"id": str(req_id), "status": "pending"}

        # Fire email to receiving DM
        from django.conf import settings
        org_name     = getattr(settings, "DEFAULT_ORG_NAME", "Icanio")
        frontend_url = getattr(settings, "FRONTEND_URL", "https://pulse.icanio.com")
        context      = _build_email_context(req, org_name, frontend_url)
        _send_email(req, "request_sent", receiving_dm, context)

        return _serialize_request(req)

    # ── List incoming ─────────────────────────────────────────────────────────

    @staticmethod
    def list_incoming(org_id, current_user, filters: dict):
        """
        All requests received by current_user (requested_to = me).
        """
        validate_org(org_id)
        qs = ResourceAllocationRequest.objects.filter(
            requested_to=current_user, is_deleted=False,
        ).select_related(
            "project",         "requested_by", "requested_to", "employee",
        )
        status_filter = filters.get("status")
        if status_filter:
            qs = qs.filter(status=status_filter)

        return ResourceRequestService._paginate(qs, filters)

    # ── List outgoing ─────────────────────────────────────────────────────────

    @staticmethod
    def list_outgoing(org_id, current_user, filters: dict):
        """
        All requests raised by current_user (requested_by = me).
        """
        validate_org(org_id)
        qs = ResourceAllocationRequest.objects.filter(
            requested_by=current_user, is_deleted=False,
        ).select_related(
            "project",         "requested_by", "requested_to", "employee",
        )
        status_filter = filters.get("status")
        if status_filter:
            qs = qs.filter(status=status_filter)

        return ResourceRequestService._paginate(qs, filters)

    # ── List all (admin) ──────────────────────────────────────────────────────

    @staticmethod
    def list_all(org_id, filters: dict):
        """
        All requests in the org — admin view, no DM restriction.
        """
        validate_org(org_id)
        qs = ResourceAllocationRequest.objects.filter(
            org_id=org_id, is_deleted=False,
        ).select_related(
            "project",         "requested_by", "requested_to", "employee",
        )
        if filters.get("status"):
            qs = qs.filter(status=filters["status"])
        if filters.get("requested_by_id"):
            qs = qs.filter(requested_by_id=filters["requested_by_id"])
        if filters.get("requested_to_id"):
            qs = qs.filter(requested_to_id=filters["requested_to_id"])
        if filters.get("project_id"):
            qs = qs.filter(project_id=filters["project_id"])

        return ResourceRequestService._paginate(qs, filters)

    # ── Approve / Reject ──────────────────────────────────────────────────────

    @staticmethod
    def approve_or_reject(request_id, org_id, data: dict, current_user):
        """
        Only the receiving DM (requested_to) can call this.
        On approve: creates project_assignments row + fires two emails.
        On reject:  saves rejection_reason + fires one email.
        Both DB changes happen inside transaction.atomic().
        Email tasks are queued AFTER the commit.
        """
        validate_org(org_id)

        req = ResourceAllocationRequest.objects.select_related(
            "project__client", "requested_by", "requested_to", "employee",
        ).filter(id=request_id, is_deleted=False).first()

        if not req:
            raise AppException(RRCodes.NotFound.REQUEST_NOT_FOUND)
        if str(req.requested_to_id) != str(current_user.id):
            raise AppException(RRCodes.Validation.NOT_THE_RECEIVER)
        if req.status != ResourceAllocationRequest.STATUS_PENDING:
            raise AppException(RRCodes.Validation.NOT_PENDING)

        new_status       = data["status"]
        rejection_reason = data.get("rejection_reason") or None

        with transaction.atomic():
            req.status     = new_status
            req.updated_by = current_user

            if new_status == "approved":
                # Create project assignment for the employee
                _create_project_assignment(req)
                req.rejection_reason = None
            else:
                req.rejection_reason = rejection_reason

            req.save(update_fields=[
                "status", "rejection_reason", "updated_by", "updated_at"
            ])

        logger.info(
            "ResourceRequestService.approve_or_reject id=%s status=%s by=%s",
            req.id, new_status, current_user.id,
        )

        # Queue email tasks outside the transaction
        from django.conf import settings
        org_name     = getattr(settings, "DEFAULT_ORG_NAME", "Icanio")
        frontend_url = getattr(settings, "FRONTEND_URL", "https://pulse.icanio.com")
        context      = _build_email_context(req, org_name, frontend_url)

        if new_status == "approved":
            # Email 1: to the requesting DM — their request was approved
            _send_email(req, "approved", req.requested_by, context)
            # Email 2: to the employee — they have been allocated
            _send_email(req, "allocated", req.employee, context)
        else:
            # Email: to the requesting DM — rejection with reason
            _send_email(req, "rejected", req.requested_by, context)

        return _serialize_request(req)

    # ── Cancel (by requesting DM) ─────────────────────────────────────────────

    @staticmethod
    def cancel(request_id, org_id, current_user):
        """
        Requesting DM cancels their own pending request.
        Soft-delete only — no emails sent.
        """
        validate_org(org_id)

        req = ResourceAllocationRequest.objects.filter(
            id=request_id, requested_by=current_user, is_deleted=False
        ).first()
        if not req:
            raise AppException(RRCodes.NotFound.REQUEST_NOT_FOUND)
        if req.status != ResourceAllocationRequest.STATUS_PENDING:
            raise AppException(RRCodes.Validation.CANNOT_CANCEL)

        req.is_deleted = True
        req.updated_by = current_user
        req.save(update_fields=["is_deleted", "updated_by", "updated_at"])

        logger.info("ResourceRequestService.cancel id=%s by=%s", req.id, current_user.id)
        return {"id": str(req.id)}

    # ── DM-01 allocates own employee directly ─────────────────────────────────

    @staticmethod
    def dm_allocate_own_employee(org_id, data: dict, dm_user):
        """
        When DM-01 directly allocates one of their own employees to a project
        (no cross-DM request needed), this creates the assignment and sends
        a notification email to the employee with full project context.

        data keys: project_id, employee_id
        """
        validate_org(org_id)

        project_id  = data["project_id"]
        employee_id = data["employee_id"]

        project = Project.objects.filter(
            id=project_id, organization_id=org_id, is_deleted=False
        ).select_related("client").first()
        if not project:
            raise AppException(RRCodes.NotFound.PROJECT_NOT_FOUND)

        # Find the employee — must be in the same org and active.
        # We do NOT filter by reporting_to=dm_user here because the calling user
        # may be an Admin or a DM whose reporting_to is not set in the DB.
        # The org-scope check is sufficient for direct allocation.
        employee = User.objects.filter(
            id=employee_id, organization_id=org_id,
            is_deleted=False, is_active=True,
        ).first()
        if not employee:
            raise AppException(RRCodes.NotFound.EMPLOYEE_NOT_FOUND)

        with transaction.atomic():
            assignment = _create_project_assignment_direct(project, employee, dm_user)

        logger.info(
            "ResourceRequestService.dm_allocate_own_employee "
            "project=%s employee=%s dm=%s",
            project.id, employee.id, dm_user.id,
        )

        # Build context — no request record, build manually
        from django.conf import settings
        org_name     = getattr(settings, "DEFAULT_ORG_NAME", "Icanio")
        frontend_url = getattr(settings, "FRONTEND_URL", "https://pulse.icanio.com")
        # Guard with client_id — project.client raises RelatedObjectDoesNotExist if null
        client = project.client if project.client_id else None

        context = {
            "organisation_name":    org_name,
            "frontend_url":         frontend_url,
            "employee_name":        f"{employee.first_name} {employee.last_name}".strip(),
            "employee_id":          _employee_id(employee),
            "employee_designation": _designation_name(employee) or "—",
            "project_name":         project.name,
            "client_name":          client.name if client else "—",
            "project_start_date":   str(project.start_date) if project.start_date else "—",
            "project_end_date":     str(project.end_date)   if project.end_date   else "—",
            "allocation_date":      timezone.now().strftime("%d %b %Y"),
            "allocated_by_own_dm":  True,
            "allocated_by_name":    f"{dm_user.first_name} {dm_user.last_name}".strip(),
            # Fields used by the template's {% if %} guards:
            "requesting_dm_name":   "",
            "receiving_dm_name":    "",
            "message":              "",
            "rejection_reason":     "",
        }

        # Fire email to the employee.
        # Tries Celery first (async). If Redis is down, falls back to
        # direct synchronous SMTP so email is never silently dropped.
        _send_email_with_fallback(
            employee, "resource_request_allocated.html", context,
            subject=f"You Have Been Allocated to {context['project_name']}",
            log_prefix="dm_allocate_own_employee",
        )

        return {
            "project_id":   str(project.id),
            "project_name": project.name,
            "employee_id":  str(employee.id),
            "employee_name": f"{employee.first_name} {employee.last_name}".strip(),
            "assignment_id": str(assignment.id),
        }

    # ── Private helpers ───────────────────────────────────────────────────────

    @staticmethod
    def _paginate(qs, filters: dict):
        import math
        page      = int(filters.get("page", 1))
        page_size = int(filters.get("page_size", 10))
        total     = qs.count()
        start     = (page - 1) * page_size
        items     = qs[start:start + page_size]

        return {
            "pagination": {
                "page":          page,
                "page_size":     page_size,
                "total_records": total,
                "total_pages":   math.ceil(total / page_size) if page_size else 1,
            },
            "results": [_serialize_request(r) for r in items],
        }


# ── Assignment helpers ────────────────────────────────────────────────────────

def _create_project_assignment(req):
    """
    Creates a ProjectAssignment for a cross-DM approved request.
    Kept outside the class so it is easy to test in isolation.
    """
    from pulse_app.model.project_assignment import ProjectAssignment
    assignment, _ = ProjectAssignment.objects.get_or_create(
        project=req.project,
        user=req.employee,
        defaults={
            "is_active":   True,
            "created_by":  req.requested_to,
            "updated_by":  req.requested_to,
        },
    )
    return assignment


def _create_project_assignment_direct(project, employee, dm_user):
    """
    Creates a ProjectAssignment when DM-01 allocates their own employee.
    """
    from pulse_app.model.project_assignment import ProjectAssignment
    assignment, _ = ProjectAssignment.objects.get_or_create(
        project=project,
        user=employee,
        defaults={
            "is_active":  True,
            "created_by": dm_user,
            "updated_by": dm_user,
        },
    )
    return assignment