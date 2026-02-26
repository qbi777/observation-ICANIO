from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework import status
from django.shortcuts import get_object_or_404
from pulse_app.model.department import Department
from pulse_app.model.organisation import Organisation
from pulse_app.model.user import User

from django.db.models import Q, Sum, Value
from django.db.models.functions import Coalesce
from math import ceil
from pulse_app.model.experience_profile import ExperienceProfile

from pulse_app.model.university import University
from pulse_app.serializers.user_serializer import UniversityDropdownSerializer

from pulse_app.serializers.user_serializer import DepartmentDesignationSerializer, PersonalProfileCreateSerializer, ReportingToDropdownSerializer
from pulse_app.model.degree import Degree
from pulse_app.serializers.user_serializer import DegreeDropdownSerializer
from django.conf import settings
import json
import os
from django.db import transaction
from pulse_app.model.educational_profile import (
    EducationProfileSchool,
    EducationalProfileCollege
)
from pulse_app.serializers.user_serializer import EducationProfileSerializer
from pulse_app.utils.exception_handler import success_response, error_response
############# USER PERSONAL PROFILE ##############

@api_view(["POST"])
@permission_classes([IsAuthenticated])
def create_personal_profile(request, org_id):

    serializer = PersonalProfileCreateSerializer(
        data=request.data,
        context={
            "request": request,
            "org_id": org_id
        }
    )

    if serializer.is_valid():
        user, profile = serializer.save()

        return Response(
            {
                "success": True,
                "message": "Personal profile created successfully",
                "data": {
                    "user_id": str(user.id),
                    "profile_id": str(profile.id),
                    "name": f"{user.first_name} {user.last_name}",
                    "email": user.email
                }
            },
            status=status.HTTP_201_CREATED
        )

    return Response(
        {
            "success": False,
            "message": serializer.errors
        },
        status=status.HTTP_400_BAD_REQUEST
    )
@api_view(['GET'])
@permission_classes([IsAuthenticated])
def dept_desig(request, org_id):

        # Validate organisation
        organisation = get_object_or_404(Organisation, id=org_id)

        # Fetch departments under organisation
        departments = Department.objects.filter(
            organization=organisation,
            is_deleted=False
        ).order_by("name")

        serializer = DepartmentDesignationSerializer(
            departments,
            many=True,
            context={"org_id": org_id}
        )

        return Response(
            {
                "success": True,
                "message": "Dept with designations fetched successfully",
                "data": serializer.data
            },
            status=status.HTTP_200_OK
        )
        
@api_view(['GET'])
@permission_classes([IsAuthenticated])
def reporting_to(request, org_id):

        # Validate organisation
        organisation = get_object_or_404(Organisation, id=org_id)

        # Fetch users allowed for reporting
        users = User.objects.filter(
            organization=organisation,
            reporting_allowed=True,
            is_deleted=False,
            is_active=True
        ).order_by("first_name")

        serializer = ReportingToDropdownSerializer(users, many=True)

        return Response(
            {
                "success": True,
                "message": "Reporting users fetched successfully",
                "data": serializer.data
            },
            status=status.HTTP_200_OK
        )
 
 ############## Educational Profile #############
 
@api_view(['GET'])
@permission_classes([IsAuthenticated])
def university_dropdown(request):

    try:
        universities = University.objects.all().values("id", "name")

        msg = settings.SUCCESS_MESSAGES["UNIV-001"]

        return Response(
            {
                "success": True,
                "message": msg["message"],
                "data": universities
            },
            status=msg["httpStatus"]
        )

    except Exception as e:
        raise e

@api_view(['GET'])
@permission_classes([IsAuthenticated])
def degree_dropdown(request):
    try:
        degrees = Degree.objects.all().values("id", "name")

        msg = settings.SUCCESS_MESSAGES["DEGREE-001"]

        return Response(
            {
                "success": True,
                "message": msg["message"],
                "data": degrees
            },
            status=msg["httpStatus"]
        )
    except Exception as e:
        raise e

@api_view(["POST"])
@permission_classes([IsAuthenticated])
def create_education_profile(request, org_id):
    try:
        serializer = EducationProfileSerializer(data=request.data)

        if not serializer.is_valid():
            return error_response("EDU-002", serializer.errors)

        data = serializer.validated_data
        user_id = request.data.get("user_id")
        try:
            profile_user = User.objects.get(id=user_id)
        except User.DoesNotExist:
            return error_response("EDU-002", "Invalid user_id")

        school_ids = []
        college_ids = []

        with transaction.atomic():

            # Save Schools
            for school in data["schools"]:
                obj = EducationProfileSchool.objects.create(
                    user = User.objects.get(id=user_id),
                    school_name=school["school_name"],
                    passing_date=school["passing_date"],
                    marks=school["marks"],
                    percentage=school["percentage"],
                    created_by=request.user,
                    updated_by=request.user
                )
                school_ids.append(str(obj.id))

            # Save Colleges
            for college in data["colleges"]:
                obj = EducationalProfileCollege.objects.create(
                    user = User.objects.get(id=user_id),
                    college_name=college["college_name"],

                    university_id=college.get("university_id"),
                    custom_university_name=college.get("custom_university_name"),

                    degree_id=college.get("degree_id"),
                    custom_degree_name=college.get("custom_degree_name"),

                    passing_year=college["passing_year"],
                    marks=college.get("marks"),
                    percentage=college["percentage"],

                    created_by=request.user,
                    updated_by=request.user
                )
                college_ids.append(str(obj.id))

        return success_response(
            "EDU-001",
            {
                "user": {
                        "id": str(profile_user.id),
                        "name": profile_user.first_name + " " + profile_user.last_name
                    },
            }
        )

    except Exception as e:
        return error_response("EDU-003", str(e))

@api_view(['POST'])
@permission_classes([IsAuthenticated])
def list_users(request, org_id):

    body = request.data
    filter_data = body.get("filter", {})

    search = filter_data.get("search", "")
    designation_id = filter_data.get("designation_id", "")

    # Slider-based experience
    min_exp = filter_data.get("min_experience")
    max_exp = filter_data.get("max_experience")

    page_size = int(body.get("page_size", 10))
    page_number = int(body.get("page_number", 1))

    queryset = User.objects.filter(
        organization_id=org_id,
        is_deleted=False,
        is_active=True
    ).prefetch_related(
        "personal_profile__designation"
    )

    # Search
    if search:
        queryset = queryset.filter(
            Q(first_name__icontains=search) |
            Q(last_name__icontains=search) |
            Q(personal_profile__designation__name__icontains=search)
        )

    # Designation Filter
    if designation_id:
        queryset = queryset.filter(
            personal_profile__designation_id=designation_id
        )

    # Experience Annotation
    queryset = queryset.annotate(
        total_exp=Coalesce(Sum("experiences__years_exp"), Value(0))
    )

    # 🎚 Slider Filtering
    if min_exp is not None:
        queryset = queryset.filter(total_exp__gte=min_exp)

    if max_exp is not None:
        queryset = queryset.filter(total_exp__lte=max_exp)

    queryset = queryset.distinct().order_by("-created_at")

    total_records = queryset.count()
    total_pages = ceil(total_records / page_size) if page_size else 1

    queryset = queryset.order_by("-created_at")

    start = (page_number - 1) * page_size
    end = start + page_size
    queryset = queryset[start:end]

    data = []

    for user in queryset:

        profile = user.personal_profile.first()  # because FK (many)

        data.append({
            "id": str(user.id),
            "name": f"{user.first_name} {user.last_name}",
            "designation": (
                profile.designation.name
                if profile and profile.designation
                else None
            ),
            "total_experience": user.total_exp
        })

    return Response(
        {
            "success": True,
            "message": "Users fetched successfully" if total_records else "No users found",
            "total_records": total_records,
            "total_pages": total_pages,
            "page": page_number,
            "page_size": page_size,
            "results": data
        },
        status=status.HTTP_200_OK
    )