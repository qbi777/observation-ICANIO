from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework import status
from django.shortcuts import get_object_or_404
from pulse_app.model.department import Department
from pulse_app.model.organisation import Organisation
from pulse_app.model.user import User

from django.db.models import Q, Sum, FloatField,Value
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
from pulse_app.serializers.user_serializer import EducationProfileSerializer, VerifyActivationSerializer, SetPasswordSerializer
from pulse_app.utils.exception_handler import success_response, error_response
from pulse_app.model.user import User
from pulse_app.services.user_service import verify_activation
from pulse_app.services.user_service import set_password
from rest_framework.permissions import AllowAny
from pulse_app.services.user_service import invite_user
import logging
logger = logging.getLogger(__name__)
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
        organisation = get_object_or_404(
            Organisation,
            id=org_id,
            is_deleted=False,
            is_active=True
        )

        user, profile = serializer.save()
        invite_user(user, organisation.name)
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
        logger.exception("Error in university_dropdown API")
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
        logger.exception("Error in degree_dropdown API")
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
                    passing_year=school["passing_year"],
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
        logger.exception("Error in creating educational_profile API")
        return error_response("EDU-003", str(e))


############### Verify Activation API ########################

@api_view(["POST"])
@permission_classes([AllowAny])
def verify_activation_api(request):
    
    serializer = VerifyActivationSerializer(data=request.data)

    if not serializer.is_valid():
        return error_response("AUTH-001", serializer.errors)

    data = verify_activation(
        serializer.validated_data["uid"],
        serializer.validated_data["token"]
    )

    return success_response("AUTH-030", data)

################# Set Password API ######################333

@api_view(["POST"])
@permission_classes([AllowAny])
def set_password_api(request):
    
    serializer = SetPasswordSerializer(data=request.data)

    if not serializer.is_valid():
        return error_response("AUTH-001", serializer.errors)

    set_password(
        serializer.validated_data["uid"],
        serializer.validated_data["password"],
        serializer.validated_data["access_token"]
    )

    return success_response("AUTH-033")

@api_view(['POST'])
@permission_classes([IsAuthenticated])
def list_users(request, org_id):

    body = request.data
    filter_data = body.get("filter", {})

    search = filter_data.get("search", "")
    designation_id = filter_data.get("designation_id", "")

    # Single slider experience value
    experience = filter_data.get("experience")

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

    # Experience Annotation (Float support)
    queryset = queryset.annotate(
        total_exp=Coalesce(
            Sum("experiences__years_exp"),
            Value(0),
            output_field=FloatField()
        )
    )

    # Exact Decimal Match
    if experience is not None and experience != "":
        queryset = queryset.filter(total_exp=float(experience))

    queryset = queryset.distinct().order_by("-created_at")

    total_records = queryset.count()
    total_pages = ceil(total_records / page_size) if page_size else 1

    start = (page_number - 1) * page_size
    end = start + page_size
    queryset = queryset[start:end]

    data = []

    for user in queryset:
        profile = user.personal_profile.first()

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

from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import IsAuthenticated, AllowAny
from rest_framework.response import Response
from rest_framework import status
from django.shortcuts import get_object_or_404
from django.db.models import Q, Sum, FloatField, Value
from django.db.models.functions import Coalesce
from django.db import transaction
from django.conf import settings
from datetime import date
from math import ceil
import logging

from pulse_app.model.organisation import Organisation
from pulse_app.model.department import Department
from pulse_app.model.designation_role import Designation       # ← Designation here
from pulse_app.model.role import Role                          # ← Role here
from pulse_app.model.user import User
from pulse_app.model.university import University
from pulse_app.model.degree import Degree
from pulse_app.model.educational_profile import EducationProfileSchool, EducationalProfileCollege
from pulse_app.model.skill_profile import SkillSet, Certification
from pulse_app.model.experience_profile import ExperienceProfile
from pulse_app.model.personal_profile import PersonalProfile   # ← verify this path is correct

from pulse_app.serializers.user_serializer import (
    DepartmentDesignationSerializer,
    PersonalProfileCreateSerializer,
    ReportingToDropdownSerializer,
    UniversityDropdownSerializer,
    DegreeDropdownSerializer,
    EducationProfileSerializer,
    VerifyActivationSerializer,
    SetPasswordSerializer,
    SkillProfileSerializer,
    UnifiedUserSerializer,
)
from pulse_app.utils.exception_handler import success_response, error_response
from pulse_app.services.user_service import verify_activation, set_password, invite_user

logger = logging.getLogger(__name__)
from pulse_app.serializers.user_serializer import UnifiedUserSerializer
from pulse_app.model.role import Role
from pulse_app.model.designation_role import Designation
from pulse_app.model.personal_profile import PersonalProfile  # adjust import to your actual path
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import IsAuthenticated, AllowAny
from rest_framework.response import Response
from rest_framework import status
from django.shortcuts import get_object_or_404
from django.db.models import Q, Sum, FloatField, Value
from django.db.models.functions import Coalesce
from django.db import transaction
from django.conf import settings
from datetime import date                          # ← was missing
from math import ceil
import logging

from pulse_app.model.organisation import Organisation
from pulse_app.model.department import Department
from pulse_app.model.user import User
from pulse_app.model.university import University
from pulse_app.model.degree import Degree
from pulse_app.model.educational_profile import EducationProfileSchool, EducationalProfileCollege
from pulse_app.model.skill_profile import SkillSet, Certification
from pulse_app.model.experience_profile import ExperienceProfile

# ↓ Fix this — open designation_role.py and use the exact class names you see there
from pulse_app.model.designation_role import Designation   # for PersonalProfile FK
# If Role is a separate model, import it separately — e.g.:
# from pulse_app.model.role import Role
# If Role IS the same as Designation, just alias it:
# from pulse_app.model.designation_role import Designation as Role

# ↓ Fix this — check your actual personal_profile model path
from pulse_app.model.personal_profile import PersonalProfile

from pulse_app.serializers.user_serializer import (
    DepartmentDesignationSerializer,
    PersonalProfileCreateSerializer,
    ReportingToDropdownSerializer,
    UniversityDropdownSerializer,
    DegreeDropdownSerializer,
    EducationProfileSerializer,
    VerifyActivationSerializer,
    SetPasswordSerializer,
    SkillProfileSerializer,
    UnifiedUserSerializer,
)
from pulse_app.utils.exception_handler import success_response, error_response
from pulse_app.services.user_service import verify_activation, set_password, invite_user

logger = logging.getLogger(__name__)
# ═══════════════════════════════════════════════════════════════
#  UNIFIED USER CRUD
# ═══════════════════════════════════════════════════════════════

@api_view(["POST"])
@permission_classes([IsAuthenticated])
def create_user(request, org_id):
    """
    Create a user with any combination of sections.
    POST /org/{org_id}/user
    Body: { "personal": {...}, "education": {...}, "skill": {...} }
    Each section is optional — send only what you have at this step.
    personal.email is required to create the User row itself.
    """
    try:
        serializer = UnifiedUserSerializer(
            data=request.data,
            context={"request": request}
        )
        if not serializer.is_valid():
            return error_response("USER-400", serializer.errors)

        data     = serializer.validated_data
        personal = data.get("personal", {})
        education = data.get("education", {})
        skill    = data.get("skill", {})

        # email is mandatory to create the User row
        if not personal.get("email"):
            return error_response("USER-400", {"personal": {"email": "Email is required to create a user."}})

        organisation = get_object_or_404(Organisation, id=org_id, is_deleted=False, is_active=True)

        with transaction.atomic():

            # ── 1. Create User ──────────────────────────────────────
            role = None
            if personal.get("role_id"):
                try:
                    role = Role.objects.get(id=personal["role_id"])
                except Role.DoesNotExist:
                    return error_response("USER-400", {"personal": {"role_id": "Invalid role ID."}})

            new_user = User.objects.create(
                first_name        = personal.get("first_name", ""),
                last_name         = personal.get("last_name", ""),
                email             = personal["email"],
                organization_id   = org_id,
                role              = role,
                reporting_to_id   = personal.get("reporting_to"),
                reporting_allowed = personal.get("reporting_allowed", False),
                created_by        = request.user,
                is_active         = False,
            )

            # ── 2. Create PersonalProfile (if personal data provided) ─
            profile = None
            if personal:
                department  = None
                designation = None

                if personal.get("department_id"):
                    try:
                        department = Department.objects.get(id=personal["department_id"])
                    except Department.DoesNotExist:
                        return error_response("USER-400", {"personal": {"department_id": "Invalid department ID."}})

                if personal.get("designation_id"):
                    try:
                        designation = Designation.objects.get(id=personal["designation_id"])
                    except Designation.DoesNotExist:
                        return error_response("USER-400", {"personal": {"designation_id": "Invalid designation ID."}})

                profile = PersonalProfile.objects.create(
                    user         = new_user,
                    employee_id  = personal.get("employee_id"),
                    phone_number = personal.get("phone_number"),
                    gender       = personal.get("gender"),
                    date_of_birth= personal.get("date_of_birth"),
                    department   = department,
                    designation  = designation,
                    hire_date    = date.today(),
                    created_by   = request.user,
                )

            # ── 3. Create Education (if provided) ─────────────────────
            school_ids, college_ids = [], []
            if education:
                for s in education.get("schools", []):
                    obj = EducationProfileSchool.objects.create(
                        user         = new_user,
                        school_name  = s["school_name"],
                        passing_year = s["passing_year"],
                        marks        = s["marks"],
                        percentage   = s["percentage"],
                        created_by   = request.user,
                        updated_by   = request.user,
                    )
                    school_ids.append(str(obj.id))

                for c in education.get("colleges", []):
                    obj = EducationalProfileCollege.objects.create(
                        user                   = new_user,
                        college_name           = c["college_name"],
                        university_id          = c.get("university_id"),
                        custom_university_name = c.get("custom_university_name"),
                        degree_id              = c.get("degree_id"),
                        custom_degree_name     = c.get("custom_degree_name"),
                        passing_year           = c["passing_year"],
                        marks                  = c.get("marks"),
                        percentage             = c["percentage"],
                        created_by             = request.user,
                        updated_by             = request.user,
                    )
                    college_ids.append(str(obj.id))

            # ── 4. Create Skill (if provided) ─────────────────────────
            skillset_id, cert_ids = None, []
            if skill:
                skillset = SkillSet.objects.create(
                    user             = new_user,
                    primary_skill    = skill.get("primary_skill"),
                    primary_skill_exp= skill.get("primary_skill_exp"),
                    secondary_skills = skill.get("secondary_skill"),
                    other_skills     = skill.get("other_skills"),
                    total_experience = skill.get("total_experience"),
                    current_role     = skill.get("current_role"),
                    profile_summary  = skill.get("profile_summary"),
                    linkedin_url     = skill.get("linkedin_url"),
                    github_url       = skill.get("github_url"),
                    other_profile_url= skill.get("other_profile_url"),
                    created_by       = request.user,
                    updated_by       = request.user,
                )
                skillset_id = str(skillset.id)

                for cert in skill.get("certifications", []):
                    obj = Certification.objects.create(
                        user               = new_user,
                        certification_name = cert["certification_name"],
                        year_of_completion = cert["year_of_completion"],
                        created_by         = request.user,
                        updated_by         = request.user,
                    )
                    cert_ids.append(str(obj.id))

        # ── Set stepper based on what was completed ────────────────
        if skill:
            new_user.stepper = 4
        elif education:
            new_user.stepper = 3
        elif personal:
            # personal complete = all core fields filled
            new_user.stepper = 2
        else:
            new_user.stepper = 1
        new_user.save(update_fields=["stepper"])

        # Send invite only if personal section was provided
        if personal:
            invite_user(new_user, organisation.name)

        return success_response("USER-001", {
            "user_id":      str(new_user.id),
            "name":         f"{new_user.first_name} {new_user.last_name}",
            "email":        new_user.email,
            "stepper":      new_user.stepper,
            "sections_saved": {
                "personal":  bool(personal),
                "education": bool(education),
                "skill":     bool(skill),
            },
            "education": {
                "schools":  school_ids,
                "colleges": college_ids,
            },
            "skill": {
                "skillset_id":    skillset_id,
                "certifications": cert_ids,
            }
        })

    except Exception as e:
        logger.exception("Error in create_user")
        return error_response("USER-500", str(e))


@api_view(["GET"])
@permission_classes([IsAuthenticated])
def get_user(request, org_id, user_id):
    """
    Fetch full user profile — personal + education + skill in one response.
    GET /org/{org_id}/user/{user_id}
    """
    try:
        try:
            user = User.objects.prefetch_related(
                "personal_profile__department",
                "personal_profile__designation",
                "role",
            ).get(id=user_id, organization_id=org_id, is_deleted=False)
        except User.DoesNotExist:
            return error_response("USER-404", "User not found")

        # ── Personal ──────────────────────────────────────────────
        profile = user.personal_profile.first()
        personal_data = {
            "employee_id":       profile.employee_id if profile else None,
            "first_name":        user.first_name,
            "last_name":         user.last_name,
            "email":             user.email,
            "phone_number":      profile.phone_number if profile else None,
            "date_of_birth":     str(profile.date_of_birth) if profile and profile.date_of_birth else None,
            "gender":            profile.gender if profile else None,
            "department":        {"id": str(profile.department.id), "name": profile.department.name} if profile and profile.department else None,
            "designation":       {"id": str(profile.designation.id), "name": profile.designation.name} if profile and profile.designation else None,
            "role":              {"id": str(user.role.id), "name": user.role.name} if user.role else None,
            "reporting_to":      str(user.reporting_to_id) if user.reporting_to_id else None,
            "reporting_allowed": user.reporting_allowed,
            "hire_date":         str(profile.hire_date) if profile and profile.hire_date else None,
            "is_active":         user.is_active,
        }

        # ── Education ─────────────────────────────────────────────
        schools = list(
            EducationProfileSchool.objects.filter(user=user)
            .values("id", "school_name", "passing_year", "marks", "percentage")
        )
        colleges = []
        for c in EducationalProfileCollege.objects.filter(user=user).select_related("university", "degree"):
            colleges.append({
                "id":                     str(c.id),
                "college_name":           c.college_name,
                "university":             {"id": str(c.university.id), "name": c.university.name} if c.university else None,
                "custom_university_name": c.custom_university_name,
                "degree":                 {"id": str(c.degree.id), "name": c.degree.name} if c.degree else None,
                "custom_degree_name":     c.custom_degree_name,
                "passing_year":           c.passing_year,
                "marks":                  str(c.marks) if c.marks else None,
                "percentage":             str(c.percentage),
            })

        # ── Skill ─────────────────────────────────────────────────
        skill_data   = {}
        cert_data    = []
        try:
            s = SkillSet.objects.get(user=user)
            skill_data = {
                "primary_skill":     s.primary_skill,
                "primary_skill_exp": str(s.primary_skill_exp) if s.primary_skill_exp else None,
                "secondary_skill":   s.secondary_skills,
                "other_skills":      s.other_skills,
                "total_experience":  str(s.total_experience) if s.total_experience else None,
                "current_role":      s.current_role,
                "profile_summary":   s.profile_summary,
                "linkedin_url":      s.linkedin_url,
                "github_url":        s.github_url,
                "other_profile_url": s.other_profile_url,
            }
        except SkillSet.DoesNotExist:
            pass

        cert_data = list(
            Certification.objects.filter(user=user)
            .values("id", "certification_name", "year_of_completion")
        )

        return success_response("USER-002", {
            "id":       str(user.id),
            "stepper":  user.stepper,
            "personal": personal_data,
            "education": {
                "schools":  schools,
                "colleges": colleges,
            },
            "skill": {
                **skill_data,
                "certifications": cert_data,
            }
        })

    except Exception as e:
        logger.exception("Error in get_user")
        return error_response("USER-500", str(e))


@api_view(["PUT"])
@permission_classes([IsAuthenticated])
def update_user(request, org_id, user_id):
    """
    Update all sections together in one call.
    PUT /org/{org_id}/user/{user_id}
    Body: { "personal": {...}, "education": {...}, "skill": {...} }
    Send only the sections you want to update.
    For education: send the full list — it will replace existing records.
    """
    try:
        try:
            user = User.objects.get(id=user_id, organization_id=org_id, is_deleted=False)
        except User.DoesNotExist:
            return error_response("USER-404", "User not found")

        serializer = UnifiedUserSerializer(
            data=request.data,
            context={"request": request, "user_id": user_id}
        )
        if not serializer.is_valid():
            return error_response("USER-400", serializer.errors)

        data      = serializer.validated_data
        personal  = data.get("personal", {})
        education = data.get("education", {})
        skill     = data.get("skill", {})

        with transaction.atomic():

            # ── 1. Update User + PersonalProfile ──────────────────
            if personal:
                # User-level fields
                if "first_name"        in personal: user.first_name = personal["first_name"]
                if "last_name"         in personal: user.last_name  = personal["last_name"]
                if "reporting_to"      in personal: user.reporting_to_id = personal["reporting_to"]
                if "reporting_allowed" in personal: user.reporting_allowed = personal["reporting_allowed"]

                if personal.get("role_id"):
                    try:
                        user.role = Role.objects.get(id=personal["role_id"])
                    except Role.DoesNotExist:
                        return error_response("USER-400", {"personal": {"role_id": "Invalid role ID."}})

                user.updated_by = request.user
                user.save()

                # PersonalProfile-level fields
                profile = user.personal_profile.first()
                if profile:
                    for field in ["employee_id", "phone_number", "gender", "date_of_birth"]:
                        if field in personal:
                            setattr(profile, field, personal[field])
                    if personal.get("department_id"):
                        try:
                            profile.department = Department.objects.get(id=personal["department_id"])
                        except Department.DoesNotExist:
                            return error_response("USER-400", {"personal": {"department_id": "Invalid department ID."}})
                    if personal.get("designation_id"):
                        try:
                            profile.designation = Designation.objects.get(id=personal["designation_id"])
                        except Designation.DoesNotExist:
                            return error_response("USER-400", {"personal": {"designation_id": "Invalid designation ID."}})
                    profile.updated_by = request.user
                    profile.save()

            # ── 2. Replace Education ───────────────────────────────
            # Strategy: if education section sent, full replace
            if education:
                EducationProfileSchool.objects.filter(user=user).delete()
                EducationalProfileCollege.objects.filter(user=user).delete()

                for s in education.get("schools", []):
                    EducationProfileSchool.objects.create(
                        user         = user,
                        school_name  = s["school_name"],
                        passing_year = s["passing_year"],
                        marks        = s["marks"],
                        percentage   = s["percentage"],
                        created_by   = request.user,
                        updated_by   = request.user,
                    )

                for c in education.get("colleges", []):
                    EducationalProfileCollege.objects.create(
                        user                   = user,
                        college_name           = c["college_name"],
                        university_id          = c.get("university_id"),
                        custom_university_name = c.get("custom_university_name"),
                        degree_id              = c.get("degree_id"),
                        custom_degree_name     = c.get("custom_degree_name"),
                        passing_year           = c["passing_year"],
                        marks                  = c.get("marks"),
                        percentage             = c["percentage"],
                        created_by             = request.user,
                        updated_by             = request.user,
                    )

            # ── 3. Upsert Skill ────────────────────────────────────
            if skill:
                SkillSet.objects.update_or_create(
                    user=user,
                    defaults={
                        "primary_skill":     skill.get("primary_skill"),
                        "primary_skill_exp": skill.get("primary_skill_exp"),
                        "secondary_skills":  skill.get("secondary_skill"),
                        "other_skills":      skill.get("other_skills"),
                        "total_experience":  skill.get("total_experience"),
                        "current_role":      skill.get("current_role"),
                        "profile_summary":   skill.get("profile_summary"),
                        "linkedin_url":      skill.get("linkedin_url"),
                        "github_url":        skill.get("github_url"),
                        "other_profile_url": skill.get("other_profile_url"),
                        "updated_by":        request.user,
                    }
                )
                # Full replace certifications
                Certification.objects.filter(user=user).delete()
                for cert in skill.get("certifications", []):
                    Certification.objects.create(
                        user               = user,
                        certification_name = cert["certification_name"],
                        year_of_completion = cert["year_of_completion"],
                        created_by         = request.user,
                        updated_by         = request.user,
                    )

        # ── Advance stepper — never go backwards ──────────────────
        if skill and user.stepper < 4:
            user.stepper = 4
        elif education and user.stepper < 3:
            user.stepper = 3
        elif personal and user.stepper < 2:
            user.stepper = 2
        user.save(update_fields=["stepper"])

        return success_response("USER-003", {
            "user_id": str(user.id),
            "name":    f"{user.first_name} {user.last_name}",
            "stepper": user.stepper,
            "sections_updated": {
                "personal":  bool(personal),
                "education": bool(education),
                "skill":     bool(skill),
            }
        })

    except Exception as e:
        logger.exception("Error in update_user")
        return error_response("USER-500", str(e))


@api_view(["DELETE"])
@permission_classes([IsAuthenticated])
def delete_user(request, org_id, user_id):
    """
    Soft delete a user.
    DELETE /org/{org_id}/user/{user_id}
    """
    try:
        try:
            user = User.objects.get(id=user_id, organization_id=org_id, is_deleted=False)
        except User.DoesNotExist:
            return error_response("USER-404", "User not found")

        user.is_deleted = True
        user.is_active  = False
        user.updated_by = request.user
        user.save()

        return success_response("USER-004", {
            "user_id": str(user_id),
        })

    except Exception as e:
        logger.exception("Error in delete_user")
        return error_response("USER-500", str(e))