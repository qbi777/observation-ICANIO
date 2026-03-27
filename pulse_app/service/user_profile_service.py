"""
User profile and dropdown service: departments, reporting-to, universities, degrees, list users, education profile.
All business logic and DB access; no request/Response.
"""
from math import ceil
from datetime import date
import logging

from django.db import transaction
from django.db.models import Q, Sum, FloatField, Value, OuterRef, Subquery
from django.db.models.functions import Coalesce

from pulse_app.model.degree import Degree
from pulse_app.model.department import Department
from pulse_app.model.designation_role import Designation
from pulse_app.model.educational_profile import EducationProfileSchool, EducationalProfileCollege
from pulse_app.model.experience_profile import ExperienceProfile
from pulse_app.model.organisation import Organisation
from pulse_app.model.personal_profile import PersonalProfile
from pulse_app.model.role import Role
from pulse_app.model.skill_profile import Certification, SkillSet
from pulse_app.model.university import University
from pulse_app.model.user import User
from pulse_app.service.organisation_service import validate_org
from pulse_app.service.unified_user_service import UnifiedUserService

logger = logging.getLogger(__name__)


class UserProfileService:
    """Business logic for user list, dropdowns, and education profile."""

    # ── Create personal profile ───────────────────────────────────────────────

    @staticmethod
    def create_personal_profile(org_id, validated_data, created_by):
        validate_org(org_id)
        with transaction.atomic():
            role = Role.objects.filter(id=validated_data["role_id"]).first()
            if not role:
                raise ValueError("Invalid role ID")

            department = Department.objects.filter(id=validated_data["department_id"]).first()
            if not department:
                raise ValueError("Invalid department ID")

            designation = Designation.objects.filter(id=validated_data["designation_id"]).first()
            if not designation:
                raise ValueError("Invalid designation ID")

            new_user = User.objects.create(
                first_name=validated_data["first_name"],
                last_name=validated_data["last_name"],
                email=validated_data["email"],
                organization_id=org_id,
                role=role,
                reporting_to_id=validated_data.get("reporting_to"),
                reporting_allowed=validated_data["reporting_allowed"],
                created_by=created_by,
                is_active=False,
            )
            profile = PersonalProfile.objects.create(
                user=new_user,
                employee_id=validated_data["employee_id"],
                phone_number=validated_data["phone_number"],
                gender=validated_data["gender"],
                date_of_birth=validated_data["date_of_birth"],
                department=department,
                designation=designation,
                hire_date=date.today(),
                created_by=created_by,
            )
            org_name = (
                Organisation.objects.filter(id=org_id)
                .values_list("name", flat=True)
                .first()
            ) or ""
            return new_user, profile, org_name

    # ── Internal: build filtered + annotated queryset ────────────────────────

    @staticmethod
    def _get_filtered_queryset(org_id, filter_params):
        """
        Build a filtered, annotated, and sorted queryset for list_users.
        Handles: search (first_name, last_name, full name, designation, employee_id),
                 designation_id filter, total_experience filter, sort_by, sort_order.
        Does NOT slice — pagination is done by the caller.
        """
        validate_org(org_id)

        search         = filter_params.get("search", "")
        designation_id = filter_params.get("designation_id", "")
        experience     = filter_params.get("experience")
        sort_by        = filter_params.get("sort_by", "created_at")
        sort_order     = filter_params.get("sort_order", "desc")

        # ── Base queryset ─────────────────────────────────────────────────────
        queryset = (
            User.objects.filter(organization_id=org_id, is_deleted=False)
            .select_related("skillset", "role", "reporting_to")
            .prefetch_related("personal_profile__designation", "personal_profile__department", "experiences")
        )

        # ── Search ────────────────────────────────────────────────────────────
        # Supports: single token (matches any field),
        #           two+ tokens (first token = first_name, last token = last_name).
        if search:
            parts = search.strip().split()

            # Every part must match at least one of the searchable fields
            broad_filter = Q()
            for part in parts:
                broad_filter &= (
                    Q(first_name__icontains=part)
                    | Q(last_name__icontains=part)
                    | Q(personal_profile__designation__name__icontains=part)
                    | Q(personal_profile__employee_id__icontains=part)
                )

            # Also try matching "first last" as a full-name pair when 2+ tokens given
            if len(parts) >= 2:
                full_name_filter = Q(
                    first_name__icontains=parts[0],
                    last_name__icontains=parts[-1],
                )
                queryset = queryset.filter(broad_filter | full_name_filter)
            else:
                queryset = queryset.filter(broad_filter)

        # ── Designation filter ────────────────────────────────────────────────
        if designation_id:
            queryset = queryset.filter(personal_profile__designation_id=designation_id)

        # ── Annotate: total experience (sum of experience rows) ───────────────
        queryset = queryset.annotate(
            total_exp=Coalesce(
                Sum("experiences__years_exp"),
                Value(0),
                output_field=FloatField(),
            )
        )

        # ── Experience filter (exact match on annotated total_exp) ────────────
        if experience is not None:
            queryset = queryset.filter(total_exp=experience)

        # ── Annotate: first school / college / university / degree ────────────
        queryset = queryset.annotate(
            school_name=Subquery(
                EducationProfileSchool.objects.filter(user=OuterRef("pk")).values("school_name")[:1]
            ),
            college_name=Subquery(
                EducationalProfileCollege.objects.filter(user=OuterRef("pk")).values("college_name")[:1]
            ),
            university_name=Subquery(
                EducationalProfileCollege.objects.filter(user=OuterRef("pk")).values("university__name")[:1]
            ),
            degree_name=Subquery(
                EducationalProfileCollege.objects.filter(user=OuterRef("pk")).values("degree__name")[:1]
            ),
            # Boolean presence — used for profile completion
            has_school=Subquery(
                EducationProfileSchool.objects.filter(user=OuterRef("pk")).values("id")[:1]
            ),
            has_college=Subquery(
                EducationalProfileCollege.objects.filter(user=OuterRef("pk")).values("id")[:1]
            ),
        )

        # ── Sort ──────────────────────────────────────────────────────────────
        allowed_sort_fields = {
            "first_name",
            "last_name",
            "email",
            "created_at",
            "role__name",
            "personal_profile__designation__name",
            "personal_profile__department__name",
            "skillset__total_experience",
            "reporting_to__first_name",
            "reporting_to__last_name",
            "school_name",
            "college_name",
            "university_name",
            "degree_name",
        }
        if sort_by not in allowed_sort_fields:
            sort_by = "created_at"

        order_prefix = "-" if sort_order == "desc" else ""
        queryset = queryset.distinct().order_by(f"{order_prefix}{sort_by}")

        return queryset

    # ── Public: list users with pagination ────────────────────────────────────

    @staticmethod
    def list_users(org_id, filter_params, page_size=10, page_number=1):
        """
        List users with filters and pagination.

        Args:
            org_id:        Organisation UUID.
            filter_params: Dict with keys: search, designation_id, experience,
                           sort_by, sort_order.
            page_size:     Records per page (passed from controller, default 10).
            page_number:   1-based page index (passed from controller, default 1).

        Returns:
            Dict with keys: results, total_records, total_pages, page, page_size.
        """
        queryset      = UserProfileService._get_filtered_queryset(org_id, filter_params)
        total_records = queryset.count()
        total_pages   = ceil(total_records / page_size) if page_size else 1

        start = (page_number - 1) * page_size
        end   = start + page_size
        page_qs = queryset[start:end]

        results = []
        for user_obj in page_qs:
            profile = user_obj.personal_profile.first()
            skill   = getattr(user_obj, "skillset", None)
            school  = EducationProfileSchool.objects.filter(user=user_obj).first()
            college = EducationalProfileCollege.objects.filter(user=user_obj).first()

            # ── Profile completion ─────────────────────────────────────────────
            personal_data_for_completion = {
                "first_name":    user_obj.first_name,
                "last_name":     user_obj.last_name,
                "email":         user_obj.email,
                "phone_number":  profile.phone_number   if profile else None,
                "date_of_birth": profile.date_of_birth  if profile else None,
                "gender":        profile.gender          if profile else None,
                "department":    profile.department      if profile else None,
                "designation":   profile.designation     if profile else None,
                "role":          user_obj.role,
                "employee_id":   profile.employee_id     if profile else None,
            }
            education_for_completion = {
                "schools":  [school]  if school  else [],
                "colleges": [college] if college else [],
            }
            skill_data_for_completion = {
                "primary_skill":    skill.primary_skill    if skill else None,
                "total_experience": skill.total_experience if skill else None,
                "profile_summary":  skill.profile_summary  if skill else None,
                "linkedin_url":     skill.linkedin_url     if skill else None,
            }
            cert_data_for_completion = list(
                Certification.objects.filter(user=user_obj).values("id")
            )

            profile_completion = UnifiedUserService.calculate_profile_completion(
                personal_data=personal_data_for_completion,
                education=education_for_completion,
                skill_data=skill_data_for_completion,
                cert_data=cert_data_for_completion,
            )

            results.append({
                "id":               str(user_obj.id),
                "employee_id":      profile.employee_id if profile else None,
                "name":             f"{user_obj.first_name} {user_obj.last_name}",
                "email":            user_obj.email,
                "designation":      profile.designation.name if profile and profile.designation else None,
                "department":       profile.department.name  if profile and profile.department  else None,
                "role":             user_obj.role.name       if user_obj.role                   else None,
                "reporting_to": (
                    f"{user_obj.reporting_to.first_name} {user_obj.reporting_to.last_name}"
                    if user_obj.reporting_to else None
                ),
                "total_experience": skill.total_experience if skill else None,
                "school_name":      school.school_name     if school   else None,
                "college_name":     college.college_name   if college  else None,
                "university_name":  getattr(user_obj, "university_name", None),
                "degree_name":      getattr(user_obj, "degree_name",     None),
                "profile_completion": profile_completion,
            })

        return {
            "results":       results,
            "total_records": total_records,
            "total_pages":   total_pages,
            "page":          page_number,
            "page_size":     page_size,
        }

    # ── Create education profile ──────────────────────────────────────────────

    @staticmethod
    def create_education_profile(user_id, validated_data, created_by):
        try:
            profile_user = User.objects.get(id=user_id)
        except User.DoesNotExist:
            raise ValueError("Invalid user_id")

        with transaction.atomic():
            for school in validated_data["schools"]:
                EducationProfileSchool.objects.create(
                    user=profile_user,
                    school_name=school["school_name"],
                    passing_year=school["passing_year"],
                    marks=school["marks"],
                    percentage=school["percentage"],
                    created_by=created_by,
                    updated_by=created_by,
                )
            for college in validated_data["colleges"]:
                EducationalProfileCollege.objects.create(
                    user=profile_user,
                    college_name=college["college_name"],
                    university_id=college.get("university_id"),
                    custom_university_name=college.get("custom_university_name"),
                    degree_id=college.get("degree_id"),
                    custom_degree_name=college.get("custom_degree_name"),
                    passing_year=college["passing_year"],
                    marks=college.get("marks"),
                    percentage=college["percentage"],
                    created_by=created_by,
                    updated_by=created_by,
                )

        return {
            "user": {
                "id":   str(profile_user.id),
                "name": f"{profile_user.first_name} {profile_user.last_name}",
            }
        }
        
    