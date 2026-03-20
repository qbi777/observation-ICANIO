"""
pulse_app/service/devops_service.py

All DevOps execution business logic and DB access.
Controllers validate input via serializers and pass serializer.validated_data as a single dict.
Service unpacks the dict here — field names are owned by the service layer.
"""
import logging
from django.db import transaction
from django.shortcuts import get_object_or_404

from pulse_app.constants.project import ProjectCodes
from pulse_app.constants.project.devops_codes import DevOpsCodes
from pulse_app.model.devops_models import Checklist, DevOpsAuditItemMaster, DevOpsReview
from pulse_app.model.organisation import Organisation
from pulse_app.model.project_review_cycle import ProjectReviewCycle
from pulse_app.model.project_reviewer import ProjectReviewer
from pulse_app.model.user import User
from pulse_app.service.organisation_service import validate_org
from pulse_app.utils.exception_handler import AppException
from pulse_app.utils.trigger_review_initialization import ensure_review_initialized


from pulse_app.service.consolidation_service import update_devops_consolidation
from pulse_app.service.consolidation_service import update_devops_consolidation
from pulse_app.model import ProjectExecutionCategory

logger = logging.getLogger(__name__)

STATUS_CHOICES = ["Yes", "No"]


def _serialize_review(review):
    # Calculate per-item max score
    item_count = DevOpsAuditItemMaster.objects.filter(
        checklist=review.checklist,
        is_deleted=False
    ).count() or 1

    per_item_max = float(review.snapshot_max_score or 0) / item_count
    return {
        "id":           str(review.id),
        "checklist_id": str(review.checklist_id),
        "checklist":    review.snapshot_checklist_name,
        "max_score":    round(per_item_max, 2),
        "audit_item":   review.audit_item,
        "status":       review.status,
        "actual_score": float(review.actual_score or 0),
        "comment":      review.comment,
        "month":        review.month,
        "year":         review.year,
    }


# ── Dropdown ──────────────────────────────────────────────────────────────────

def get_devops_dropdown_users(org_id):
    validate_org(org_id)
    return User.objects.filter(
        personal_profile__designation__name__in=["DevOps Engineer", "Senior DevOps Engineer"],
        personal_profile__designation__is_deleted=False,
        organization_id=org_id,
        is_deleted=False,
    ).distinct()


# ── Checklist CRUD ────────────────────────────────────────────────────────────

class DevOpsChecklistService:

    @staticmethod
    def create(org_id, data: dict, user):
        """data = DevOpsChecklistCreateSerializer.validated_data"""
        validate_org(org_id)
        name   = data["checklist"]
        scores = data.get("scores", 10)

        if not name:
            raise AppException(DevOpsCodes.Validation.DEVOPS_CHECKLIST_ERROR)
        if Checklist.objects.filter(org_id=org_id, checklist=name, is_deleted=False).exists():
            raise AppException(DevOpsCodes.Validation.DEVOPS_CHECKLIST_DUPLICATE)

        with transaction.atomic():
            checklist = Checklist.objects.create(
                org_id=org_id, checklist=name, scores=scores,
                created_by=user, updated_by=user,
            )
        logger.info("DevOpsChecklistService.create org=%s name=%s", org_id, name)
        return {"id": str(checklist.id), "checklist": checklist.checklist, "scores": checklist.scores}

    @staticmethod
    def update(checklist_id, data: dict, user):
        """data = DevOpsChecklistUpdateSerializer.validated_data"""
        checklist  = get_object_or_404(Checklist, id=checklist_id, is_deleted=False)
        old_name   = checklist.checklist
        old_scores = checklist.scores

        checklist.checklist  = data["checklist"].strip()
        checklist.scores     = data["scores"]
        checklist.updated_by = user
        checklist.save(update_fields=["checklist", "scores", "updated_by", "updated_at"])

        affected = DevOpsReview.objects.filter(snapshot_checklist_name=old_name).count()
        logger.info("DevOpsChecklistService.update id=%s", checklist_id)
        return {
            "id":        str(checklist.id),
            "checklist": checklist.checklist,
            "scores":    checklist.scores,
            "snapshot_note": (
                f"{affected} existing review row(s) still reference '{old_name}' "
                f"(max_score={old_scores}) — correct by design."
            ) if affected > 0 else None,
        }

    @staticmethod
    def delete(checklist_id, user):
        checklist = get_object_or_404(Checklist, id=checklist_id, is_deleted=False)
        with transaction.atomic():
            master_deleted = DevOpsAuditItemMaster.objects.filter(
                checklist=checklist, is_deleted=False
            ).update(is_deleted=True)
            checklist.is_deleted = True
            checklist.updated_by = user
            checklist.save(update_fields=["is_deleted", "updated_by", "updated_at"])
        review_count = DevOpsReview.objects.filter(checklist=checklist).count()
        logger.info("DevOpsChecklistService.delete id=%s", checklist_id)
        return {
            "id":                             str(checklist.id),
            "audit_item_masters_deleted":     master_deleted,
            "existing_review_rows_preserved": review_count,
            "snapshot_note":                  "Existing review rows are unaffected.",
        }


# ── Review ────────────────────────────────────────────────────────────────────

class DevOpsReviewService:

    @staticmethod
    def upsert_review(project, org_id, data: dict, user):
        """data = DevOpsReviewCreateSerializer.validated_data

        Scoring rules (per CSV):
          - Each checklist group (e.g. "Access & Authentication") has a max_score (e.g. 10).
          - Each audit item under that group has its OWN actual_score entered by the reviewer.
          - actual_score is submitted directly by the reviewer — it is NOT auto-derived from status.
          - status="No" means actual_score must be 0 (enforced here).
          - The checklist max_score is the CEILING for the whole group, not a per-item score.
          - total_actual_score = sum of all audit items' actual_scores.
          - overall_max_score  = sum of all checklist max_scores (typically 100).
        """
        validate_org(org_id)
        checklist_id = data["checklist"]
        audit_item   = data["audit_item"]
        status_val   = data["status"]
        month        = data["month"]
        year         = int(data["year"])
        comment      = data.get("comment", "")
        # Reviewer-supplied actual score for this specific audit item
        actual_score = float(data.get("actual_score") or 0)

        if status_val not in STATUS_CHOICES:
            raise AppException(DevOpsCodes.Validation.DEVOPS_REVIEW_ERROR)
        
        checklist_id = data["checklist"]
        checklist = get_object_or_404(
            Checklist,
            id=checklist_id,
            org_id=org_id,
            is_deleted=False
        )
        item_count = DevOpsAuditItemMaster.objects.filter(
            checklist=checklist,
            is_deleted=False
        ).count() or 1

        if item_count == 0:
            item_count = 1  

        per_item_score = float(checklist.scores or 0) / item_count

        # Enforce: No → score must be 0
        if status_val == "Yes":
            actual_score = round(per_item_score, 2)
        else:
            actual_score = 0.0

        checklist = get_object_or_404(Checklist, id=checklist_id, org_id=org_id, is_deleted=False)
        ensure_review_initialized(project, org_id, "devops", month, year)

        existing  = DevOpsReview.objects.filter(
            project=project, checklist=checklist, audit_item=audit_item,
            month=month, year=year,
        ).first()
        # snapshot_max_score is the checklist group ceiling (stored at init time)
        snapshot_max = (
            existing.snapshot_max_score
            if existing and existing.snapshot_max_score is not None
            else float(checklist.scores or 0)
        )

        review, _ = DevOpsReview.objects.update_or_create(
            project=project, checklist=checklist, audit_item=audit_item,
            month=month, year=year,
            defaults={
                "org_id":              org_id,
                "status":              status_val,
                "actual_score":        actual_score,
                "snapshot_max_score":  snapshot_max,
                "comment":             comment,
                "updated_by":          user,
            },
        )
        logger.info(
            "DevOpsReviewService.upsert project=%s checklist=%s item=%s status=%s score=%s month=%s",
            project.id, checklist_id, audit_item, status_val, actual_score, month,
        )
        # Keep consolidation table in sync
        update_devops_consolidation(project, org_id, month, year, user)
        return _serialize_review(review)

    @staticmethod
    def update_review(review_id, data: dict, user):

        review     = get_object_or_404(DevOpsReview, id=review_id)
        status_val = data["status"]
        comment    = data.get("comment", "")

        if status_val not in STATUS_CHOICES:
            raise AppException(DevOpsCodes.Validation.DEVOPS_REVIEW_ERROR)

        # Auto assign score
        # Recalculate per item score
        item_count = DevOpsAuditItemMaster.objects.filter(
            checklist=review.checklist,
            is_deleted=False
        ).count()

        if item_count == 0:
            item_count = 1

        per_item_score = float(review.snapshot_max_score or 0) / item_count

        if status_val == "Yes":
            actual_score = round(per_item_score, 2)
        else:
            actual_score = 0.0

        review.status       = status_val
        review.actual_score = actual_score
        review.comment      = comment
        review.updated_by   = user

        review.save(update_fields=[
            "status",
            "actual_score",
            "comment",
            "updated_by",
            "updated_at"
        ])

        logger.info(
            "DevOpsReviewService.update_review id=%s status=%s score=%s",
            review_id, status_val, actual_score
        )

        update_devops_consolidation(
            review.project,
            str(review.org_id),
            review.month,
            review.year,
            user
        )

        return _serialize_review(review)
    @staticmethod
    def delete_review(review_id):
        review        = get_object_or_404(DevOpsReview, id=review_id)
        review_id_str = str(review.id)
        review.delete()
        logger.info("DevOpsReviewService.delete_review id=%s", review_id)
        return {"id": review_id_str}

    @staticmethod
    def get_execution_tree(project, org_id, month, year):
        validate_org(org_id)
        cycle          = ProjectReviewCycle.objects.filter(
            project=project, review_type="devops", month=month, year=year
        ).first()
        review_started = cycle is not None

        reviewer_obj  = ProjectReviewer.objects.filter(project=project).select_related("devops").first()
        reviewer_user = reviewer_obj.devops if reviewer_obj else None
        reviewer_data = (
            {"id": str(reviewer_user.id), "name": f"{reviewer_user.first_name} {reviewer_user.last_name}".strip()}
            if reviewer_user else None
        )

        review_map = {}
        if review_started:
            for r in DevOpsReview.objects.filter(project=project, month=month, year=year):
                review_map[(str(r.checklist_id), r.audit_item)] = r

        checklists   = Checklist.objects.filter(org_id=org_id, is_deleted=False)
        total_actual = 0.0
        overall_max  = 0.0
        data         = []

        for checklist in checklists:
            if review_started:
                cl_reviews  = [r for r in review_map.values() if str(r.checklist_id) == str(checklist.id)]
                first       = cl_reviews[0] if cl_reviews else None
                cl_name     = first.snapshot_checklist_name if first and first.snapshot_checklist_name else checklist.checklist
                max_score   = first.snapshot_max_score if first and first.snapshot_max_score is not None else float(checklist.scores or 0)
                cl_actual   = sum(float(r.actual_score or 0) for r in cl_reviews)
                score_pct   = round((cl_actual / max_score) * 100, 2) if max_score else 0.0
                total_actual += cl_actual
                categories = ProjectExecutionCategory.objects.filter(
                    project=project,
                    review_type="devops"
                )

                total_target = sum(float(c.weight_percentage or 0) for c in categories)

                # Distribute checklist max_score equally across its audit items
                item_count = DevOpsAuditItemMaster.objects.filter(
                    checklist=checklist,
                    is_deleted=False
                ).count() or 1
                per_item_max      = round(max_score / item_count, 2)
                
                items_data = []
                for r in sorted(cl_reviews, key=lambda x: str(x.created_at)):

                    item_max = round(max_score / item_count, 2)

                    actual_score = item_max if r.status == "Yes" else 0.0

                    items_data.append({
                        "id":           str(r.id),
                        "audit_item":   r.audit_item,
                        "status":       r.status,
                        "actual_score": actual_score,
                        "max_score":    item_max,
                        "comment":      r.comment,
                    })
                data.append({
                    "id":                 str(checklist.id),
                    "checklist":          cl_name,
                    "max_score":          max_score,       # checklist ceiling stays as-is
                    "total_actual_score": round(cl_actual, 2),
                    "score_percentage":   score_pct,
                    "audit_items":        items_data,
                })
            else:
                master_items = list(DevOpsAuditItemMaster.objects.filter(
                    checklist=checklist, is_deleted=False
                ).values_list("audit_item", flat=True))
                max_score    = float(checklist.scores or 0)

                categories = ProjectExecutionCategory.objects.filter(
                    org_id=org_id,
                    is_deleted=False
                )

                total_target = sum(float(c.weight_percentage or 0) for c in categories)

                # Distribute checklist max_score equally across its audit items
                item_count   = len(master_items) if master_items else 1
                per_item_max = round(max_score / item_count, 2)

                data.append({
                    "id":                 str(checklist.id),
                    "checklist":          checklist.checklist,
                    "max_score":          max_score,       # checklist ceiling stays as-is
                    "total_actual_score": 0.0,
                    "score_percentage":   0.0,
                    "audit_items": [
                        {"id": None, "audit_item": ai, "status": None,
                         "actual_score": None, "max_score": per_item_max, "comment": None}
                        for ai in master_items
                    ],
                })

        return {
            "org_id":             str(org_id),
            "project_id":         str(project.id),
            "project_name":       project.name,
            "month":              month,
            "year":               year,
            "review_started":     review_started,
            "cycle_status":       cycle.status if cycle else None,
            "reviewer":           reviewer_data,
            "total_actual_score": round(total_actual, 2),
            "total_target":       round(total_target, 2),
            "overall_percentage": round((total_actual / total_target) * 100, 2) if total_target else 0.0,
            "data":               data,
        }

    @staticmethod
    def migrate_audit_items_for_active_org():
        org = Organisation.objects.filter(is_deleted=False).first()
        if not org:
            raise AppException(ProjectCodes.NotFound.PROJECT_NOT_FOUND)
        return DevOpsReviewService.migrate_audit_items(str(org.id))

    @staticmethod
    def migrate_audit_items(org_id):
        validate_org(org_id)
        existing_pairs = DevOpsReview.objects.values("checklist_id", "audit_item").distinct()
        created_count  = 0
        skipped_count  = 0

        for pair in existing_pairs:
            checklist_id = pair["checklist_id"]
            audit_item   = pair["audit_item"]
            if not audit_item or not checklist_id:
                skipped_count += 1
                continue
            try:
                checklist = Checklist.objects.get(id=checklist_id)
            except Checklist.DoesNotExist:
                skipped_count += 1
                continue
            _, created = DevOpsAuditItemMaster.objects.get_or_create(
                checklist=checklist, audit_item=audit_item,
                defaults={"org_id": org_id, "is_deleted": False},
            )
            if created:
                created_count += 1
            else:
                skipped_count += 1

        DevOpsAuditItemMaster.objects.filter(org_id__isnull=True).update(org_id=org_id)
        total_master = DevOpsAuditItemMaster.objects.filter(is_deleted=False).count()
        logger.info("migrate_audit_items done created=%d skipped=%d total=%d", created_count, skipped_count, total_master)
        return {"created": created_count, "already_existed": skipped_count, "total_in_master": total_master}