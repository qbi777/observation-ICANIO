"""
User profile and dropdown service: departments, reporting-to, universities, degrees, list users, education profile.
All business logic and DB access; no request/Response.
"""
from math import ceil

from django.db.models import Q, Sum, FloatField, Value
from django.db.models.functions import Coalesce
from django.shortcuts import get_object_or_404
from django.db import transaction

from datetime import date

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


class UserProfileService:
    """Business logic for user list, dropdowns, and education profile."""

    @staticmethod
    def create_personal_profile(org_id, validated_data, created_by):
        """Create user and personal profile. Returns (user, profile). Raises ValidationError on invalid FKs."""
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
    def get_departments_designations(org_id):
        """Return departments with designations for org (for serializer)."""
        organisation = get_object_or_404(Organisation, id=org_id)
        return Department.objects.filter(
            organization=organisation, is_deleted=False
        ).order_by("name")

    @staticmethod
    def get_reporting_to_users(org_id):
        """Return users allowed for reporting dropdown."""
        organisation = get_object_or_404(Organisation, id=org_id)
        return User.objects.filter(
            organization=organisation,
            reporting_allowed=True,
            is_deleted=False,
            is_active=True,
        ).order_by("first_name")

    @staticmethod
    def get_universities():
        """Return all universities as values list (id, name)."""
        return list(University.objects.all().values("id", "name"))

    @staticmethod
    def get_degrees():
        """Return all degrees as values list (id, name)."""
        return list(Degree.objects.all().values("id", "name"))

    @staticmethod
    def list_users(org_id, filter_params, page_size, page_number):
        """
        List users with search, designation filter, experience filter, pagination.
        Returns dict: queryset (sliced), total_records, total_pages, page, page_size, results (list of dicts).
        """
        search = filter_params.get("search", "")
        designation_id = filter_params.get("designation_id", "")
        experience = filter_params.get("experience")

        queryset = User.objects.filter(
            organization_id=org_id,
            is_deleted=False,
            is_active=True,
        ).prefetch_related("personal_profile__designation")

        if search:
            queryset = queryset.filter(
                Q(first_name__icontains=search)
                | Q(last_name__icontains=search)
                | Q(personal_profile__designation__name__icontains=search)
            )
        if designation_id:
            queryset = queryset.filter(
                personal_profile__designation_id=designation_id
            )

        queryset = queryset.annotate(
            total_exp=Coalesce(
                Sum("experiences__years_exp"),
                Value(0),
                output_field=FloatField(),
            )
        )
        if experience is not None and experience != "":
            queryset = queryset.filter(total_exp=float(experience))

        queryset = queryset.distinct().order_by("-created_at")
        total_records = queryset.count()
        total_pages = ceil(total_records / page_size) if page_size else 1
        start = (page_number - 1) * page_size
        end = start + page_size
        page_queryset = queryset[start:end]

        results = []
        for user in page_queryset:
            profile = user.personal_profile.first()
            results.append({
                "id": str(user.id),
                "name": f"{user.first_name} {user.last_name}",
                "designation": (
                    profile.designation.name
                    if profile and profile.designation
                    else None
                ),
                "total_experience": user.total_exp,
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
        """
        Create school and college records from validated_data. Returns dict with user id and name.
        Raises ValueError if user_id not found.
        """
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
