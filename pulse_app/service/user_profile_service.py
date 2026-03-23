"""
User profile and dropdown service: departments, reporting-to, universities, degrees, list users, education profile.
All business logic and DB access; no request/Response.
"""
from math import ceil
from django.db.models.functions import Concat
from django.db.models import Value

from django.db.models import Q, Sum, FloatField, Value
from django.db.models.functions import Coalesce
from django.shortcuts import get_object_or_404
from django.db import transaction
from django.db.models import OuterRef, Subquery
from datetime import date
import logging

logger = logging.getLogger(__name__)
from pulse_app.model.department import Department
from pulse_app.model.designation_role import Designation
from pulse_app.model.organisation import Organisation
from pulse_app.model.personal_profile import PersonalProfile
from pulse_app.model.role import Role
from pulse_app.model.user import User
from pulse_app.model.university import University
from pulse_app.model.degree import Degree
from pulse_app.model.educational_profile import (
    EducationProfileSchool,
    EducationalProfileCollege,
)
from pulse_app.model.experience_profile import ExperienceProfile
from pulse_app.model.skill_profile import SkillSet, Certification

from pulse_app.service.organisation_service import validate_org
from pulse_app.service.unified_user_service import UnifiedUserService


class UserProfileService:
    """Business logic for user list, dropdowns, and education profile."""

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
            org_name = Organisation.objects.filter(id=org_id).values_list("name", flat=True).first() or ""
            return new_user, profile, org_name

    @staticmethod
    def _get_filtered_queryset(org_id, filter_params):
        """Build filtered, annotated, and sorted queryset."""
        validate_org(org_id)
        """
        List users with search, designation filter, experience filter, pagination.
        Each result includes a profile_completion breakdown.
        """

        search = filter_params.get("search", "")
        designation_id = filter_params.get("designation_id", "")
        experience = filter_params.get("experience")
        sort_by = filter_params.get("sort_by", "created_at")
        sort_order = filter_params.get("sort_order", "desc")

        # Base queryset
        queryset = User.objects.filter(
            organization_id=org_id,
            is_deleted=False,
        ).select_related("skillset", "role")\
         .prefetch_related("personal_profile__designation", "experiences")

        # Search filter
        if search:
            q = Q()
            for part in search.strip().split():
                q &= (
        ).select_related("skillset", "role"
        ).prefetch_related("personal_profile__designation", "experiences")

        logger.info(f"Initial queryset: {queryset}")

        # ---- Search ----
        if search:
            parts = search.strip().split()
            search_query = Q()
            for part in parts:
                search_query &= (
                    Q(first_name__icontains=part)
                    | Q(last_name__icontains=part)
                    | Q(personal_profile__designation__name__icontains=part)
                    | Q(personal_profile__employee_id__icontains=part)
                )
            queryset = queryset.filter(search_query)

        # ---- Designation Filter ----
        if designation_id:
            queryset = queryset.filter(personal_profile__designation_id=designation_id)

        # Experience annotation
        queryset = queryset.annotate(
            total_exp=Coalesce(Sum("experiences__years_exp"), Value(0), output_field=FloatField())
        )

        school_subquery = EducationProfileSchool.objects.filter(
            user=OuterRef("pk")
        ).values("school_name")[:1]
        queryset = queryset.annotate(school_name=Subquery(school_subquery))

        college_subquery = EducationalProfileCollege.objects.filter(
            user=OuterRef("pk")
        ).values("college_name")[:1]
        queryset = queryset.annotate(college_name=Subquery(college_subquery))

        university_subquery = EducationalProfileCollege.objects.filter(
            user=OuterRef("pk")
        ).values("university__name")[:1]
        queryset = queryset.annotate(university_name=Subquery(university_subquery))

        degree_subquery = EducationalProfileCollege.objects.filter(
            user=OuterRef("pk")
        ).values("degree__name")[:1]
        queryset = queryset.annotate(degree_name=Subquery(degree_subquery))

        # ── Annotate school/college presence for completion (boolean) ──────────
        has_school_subquery = EducationProfileSchool.objects.filter(
            user=OuterRef("pk")
        ).values("id")[:1]
        queryset = queryset.annotate(has_school=Subquery(has_school_subquery))

        has_college_subquery = EducationalProfileCollege.objects.filter(
            user=OuterRef("pk")
        ).values("id")[:1]
        queryset = queryset.annotate(has_college=Subquery(has_college_subquery))

        if experience is not None and experience != "":
            queryset = queryset.filter(total_exp=float(experience))

        allowed_sort_fields = [
            "first_name", "last_name", "role__name", "created_at",
            "personal_profile__designation__name", "skillset__total_experience",
            "personal_profile__department__name", "reporting_to__first_name",
            "reporting_to__last_name", "email", "school_name", "college_name",
            "university_name", "degree_name"
        ]
        if sort_by not in allowed_sort_fields:
            sort_by = "created_at"
        prefix = "-" if sort_order == "desc" else ""
        queryset = queryset.order_by(f"{prefix}{sort_by}")

        return queryset.distinct()

        if sort_order == "desc":
            queryset = queryset.distinct().order_by(f"-{sort_by}")
        else:
            queryset = queryset.distinct().order_by(sort_by)

        total_records = queryset.count()
        total_pages = ceil(total_records / page_size) if page_size else 1

        start = (page_number - 1) * page_size
        end = start + page_size
        page_queryset = queryset[start:end]

        results = []
        for user in page_queryset:
            profile = user.personal_profile.first()
            skill = getattr(user, "skillset", None)
            school = EducationProfileSchool.objects.filter(user=user).first()
            college = EducationalProfileCollege.objects.filter(user=user).first()
            university = getattr(user, "university_name", None)
            degree = getattr(user, "degree_name", None)

            # ── Build lightweight dicts for completion calculator ──────────────
            personal_data_for_completion = {
                "first_name":   user.first_name,
                "last_name":    user.last_name,
                "email":        user.email,
                "phone_number": profile.phone_number if profile else None,
                "date_of_birth": profile.date_of_birth if profile else None,
                "gender":       profile.gender if profile else None,
                "department":   profile.department if profile else None,
                "designation":  profile.designation if profile else None,
                "role":         user.role,
                "employee_id":  profile.employee_id if profile else None,
            }

            education_for_completion = {
                "schools":  [school] if school else [],
                "colleges": [college] if college else [],
            }

            skill_data_for_completion = {
                "primary_skill":   skill.primary_skill if skill else None,
                "total_experience": skill.total_experience if skill else None,
                "profile_summary": skill.profile_summary if skill else None,
                "linkedin_url":    skill.linkedin_url if skill else None,
                
            }

            cert_data_for_completion = list(
                Certification.objects.filter(user=user).values("id")
            )

            profile_completion = UnifiedUserService.calculate_profile_completion(
                personal_data=personal_data_for_completion,
                education=education_for_completion,
                skill_data=skill_data_for_completion,
                cert_data=cert_data_for_completion,
            )

            results.append({
                "id": str(user.id),
                "employee_id": profile.employee_id if profile else None,
                "name": f"{user.first_name} {user.last_name}",
                "email": user.email,
                "designation": (
                    profile.designation.name
                    if profile and profile.designation
                    else None
                ),
                "reporting_to": (
                    f"{user.reporting_to.first_name} {user.reporting_to.last_name}"
                    if user.reporting_to
                    else None
                ),
                "role": (
                    user.role.name if user.role else None
                ),
                "department": (
                    profile.department.name
                    if profile and profile.department
                    else None
                ),
                "total_experience": (
                    skill.total_experience if skill else None
                ),
                "school_name":    school.school_name if school else None,
                "college_name":   college.college_name if college else None,
                "university_name": university if university else None,
                "degree_name":    degree if degree else None,

                # ── Profile completion ─────────────────────────────────────────
                "profile_completion": profile_completion,
            })

        return {
            "results": results,
            "total_records": total_records,
            "total_pages": total_pages,
            "page": page_number,
            "page_size": page_size,
        }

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
                "id": str(profile_user.id),
                "name": f"{profile_user.first_name} {profile_user.last_name}",
            },
        }