"""
pulse_app/service/unified_user_service.py

All business logic for User CRUD (create, read, update, delete) including
personal profile, education, and skill sections.
Controllers call these methods and raise AppException on failure.
"""
import logging
from datetime import date

from django.db import transaction

from pulse_app.model.organisation import Organisation
from pulse_app.model.user import User
from pulse_app.model.role import Role
from pulse_app.model.department import Department
from pulse_app.model.designation_role import Designation
from pulse_app.model.personal_profile import PersonalProfile
from pulse_app.model.educational_profile import EducationProfileSchool, EducationalProfileCollege
from pulse_app.model.skill_profile import SkillSet, Certification
from pulse_app.service.user_service import invite_user
from pulse_app.utils.exception_handler import AppException

from pulse_app.service.organisation_service import validate_org
from ..constants.user_codes import UserCodes

logger = logging.getLogger(__name__)


# ── Profile completion weights ────────────────────────────────────────────────
#
#  Personal  : 40%  — 10 fields × 4 % each
#  Education : 30%  — school present (15%) + college present (15%)
#  Skill     : 30%  — 5 fields × 6% each
#
_PERSONAL_FIELDS = [
    "first_name",
    "last_name",
    "email",
    "phone_number",
    "date_of_birth",
    "gender",
    "department",
    "designation",
    "role",
    "employee_id",
]  # 10 fields × 4% = 40%

_SKILL_FIELDS = [
    "primary_skill",
    "total_experience",
    "profile_summary",
    "linkedin_url",
    # "certifications",
]  # 4 fields × 6% = 30%


class UnifiedUserService:
    """Handles all CRUD operations for the unified user profile."""

    # ── Profile Completion ────────────────────────────────────────────────────

    @staticmethod
    def calculate_profile_completion(personal_data: dict, education: dict, skill_data: dict, cert_data: list) -> dict:
        """
        Calculate profile completion percentage broken down by section.

        Args:
            personal_data : dict returned from get_user personal block
            education     : dict with keys "schools" (list) and "colleges" (list)
            skill_data    : dict returned from get_user skill block (without certifications)
            cert_data     : list of certification dicts

        Returns:
            {
                "total_percentage": int,          # 0-100
                "personal_percentage": int,       # 0-40
                "education_percentage": int,      # 0-30
                "skill_percentage": int,          # 0-30
                "breakdown": {
                    "personal":  {"filled": int, "total": 10},
                    "education": {"school": bool, "college": bool},
                    "skill":     {"filled": int, "total": 5},
                }
            }
        """
        # ── Personal (40%) ────────────────────────────────────────────────────
        personal_filled = 0
        for field in _PERSONAL_FIELDS:
            value = personal_data.get(field)
            # Nested dicts (department / designation / role) count when non-None
            if isinstance(value, dict):
                if value:
                    personal_filled += 1
            elif value not in (None, "", []):
                personal_filled += 1

        personal_pct = personal_filled * 4  # max 40

        # ── Education (30%) ───────────────────────────────────────────────────
        has_school  = bool(education.get("schools"))
        has_college = bool(education.get("colleges"))
        education_pct = (15 if has_school else 0) + (15 if has_college else 0)  # max 30

        # ── Skill (30%) ───────────────────────────────────────────────────────
        skill_check = skill_data
        skill_filled = 0
        for field in _SKILL_FIELDS:
            value = skill_check.get(field)
            if value not in (None, "", [], 0):
                skill_filled += 1

        skill_pct = int((skill_filled / len(_SKILL_FIELDS)) * 30)

        total_pct = personal_pct + education_pct + skill_pct

        return {
            "total_percentage": total_pct,
            "personal_percentage": personal_pct,
            "education_percentage": education_pct,
            "skill_percentage": skill_pct,
            "breakdown": {
                "personal":  {"filled": personal_filled, "total": len(_PERSONAL_FIELDS)},
                "education": {"school": has_school, "college": has_college},
                "skill":     {"filled": skill_filled, "total": len(_SKILL_FIELDS)},
            },
        }

    # ── Create ────────────────────────────────────────────────────────────────

    @staticmethod
    def create_user(org_id, validated_data, request_user):
        validate_org(org_id)
        """
        Create a user with personal, education, and/or skill sections.
        Returns dict with created IDs and metadata.
        Raises AppException on validation failures.
        """
        personal = validated_data.get("personal", {})
        education = validated_data.get("education", {})
        skill = validated_data.get("skill", {})

        if not personal.get("email"):
            raise AppException(UserCodes.Validation.INVALID_USER_DATA)

        org = Organisation.objects.filter(id=org_id, is_deleted=False, is_active=True).first()
        if not org:
            raise AppException("ORGANISATION_NOT_FOUND")

        with transaction.atomic():
            # ── 1. Create User Row ────────────────────────────────────────────
            role = None
            if personal.get("role_id"):
                role = Role.objects.filter(id=personal["role_id"]).first()
                if not role:
                    raise AppException(UserCodes.Validation.INVALID_USER_DATA)

            new_user = User.objects.create(
                first_name=personal.get("first_name", ""),
                last_name=personal.get("last_name", ""),
                email=personal["email"],
                organization_id=org_id,
                role=role,
                reporting_to_id=personal.get("reporting_to"),
                reporting_allowed=personal.get("reporting_allowed", False),
                created_by=request_user,
                is_active=False,
            )
            logger.info("Created user id=%s org=%s", new_user.id, org_id)

            # ── 2. Create PersonalProfile ─────────────────────────────────────
            profile = None
            if personal:
                department = None
                designation = None

                if personal.get("department_id"):
                    department = Department.objects.filter(id=personal["department_id"]).first()
                    if not department:
                        raise AppException(UserCodes.Validation.INVALID_USER_DATA)

                if personal.get("designation_id"):
                    designation = Designation.objects.filter(id=personal["designation_id"]).first()
                    if not designation:
                        raise AppException(UserCodes.Validation.INVALID_USER_DATA)

                profile = PersonalProfile.objects.create(
                    user=new_user,
                    employee_id=personal.get("employee_id"),
                    phone_number=personal.get("phone_number"),
                    gender=personal.get("gender"),
                    date_of_birth=personal.get("date_of_birth"),
                    department=department,
                    designation=designation,
                    hire_date=date.today(),
                    created_by=request_user,
                )

            # ── 3. Create Education ───────────────────────────────────────────
            school_ids, college_ids = [], []
            if education:
                for s in education.get("schools", []):
                    obj = EducationProfileSchool.objects.create(
                        user=new_user,
                        school_name=s["school_name"],
                        passing_year=s["passing_year"],
                        marks=s["marks"],
                        percentage=s["percentage"],
                        created_by=request_user,
                        updated_by=request_user,
                    )
                    school_ids.append(str(obj.id))

                for c in education.get("colleges", []):
                    obj = EducationalProfileCollege.objects.create(
                        user=new_user,
                        college_name=c["college_name"],
                        university_id=c.get("university_id"),
                        custom_university_name=c.get("custom_university_name"),
                        degree_id=c.get("degree_id"),
                        custom_degree_name=c.get("custom_degree_name"),
                        passing_year=c["passing_year"],
                        marks=c.get("marks"),
                        percentage=c["percentage"],
                        created_by=request_user,
                        updated_by=request_user,
                    )
                    college_ids.append(str(obj.id))

            # ── 4. Create Skill ───────────────────────────────────────────────
            skillset_id, cert_ids = None, []
            if skill:
                skillset = SkillSet.objects.create(
                    user=new_user,
                    primary_skill=skill.get("primary_skill"),
                    primary_skill_exp=skill.get("primary_skill_exp"),
                    secondary_skills=skill.get("secondary_skill"),
                    other_skills=skill.get("other_skills"),
                    total_experience=skill.get("total_experience"),
                    current_role=skill.get("current_role"),
                    profile_summary=skill.get("profile_summary"),
                    linkedin_url=skill.get("linkedin_url"),
                    github_url=skill.get("github_url"),
                    other_profile_url=skill.get("other_profile_url"),
                    created_by=request_user,
                    updated_by=request_user,
                )
                skillset_id = str(skillset.id)

                for cert in skill.get("certifications", []):
                    obj = Certification.objects.create(
                        user=new_user,
                        certification_name=cert["certification_name"],
                        year_of_completion=cert["year_of_completion"],
                        created_by=request_user,
                        updated_by=request_user,
                    )
                    cert_ids.append(str(obj.id))

        # ── Stepper ───────────────────────────────────────────────────────────
        if skill:
            new_user.stepper = 4
        elif education:
            new_user.stepper = 3
        elif personal:
            new_user.stepper = 2
        else:
            new_user.stepper = 1
        new_user.save(update_fields=["stepper"])

        if personal:
            invite_user(new_user, org.name)

        return {
            "user_id": str(new_user.id),
            "name": f"{new_user.first_name} {new_user.last_name}",
            "email": new_user.email,
            "stepper": new_user.stepper,
            "sections_saved": {
                "personal": bool(personal),
                "education": bool(education),
                "skill": bool(skill),
            },
            "education": {"schools": school_ids, "colleges": college_ids},
            "skill": {"skillset_id": skillset_id, "certifications": cert_ids},
        }

    # ── Read ──────────────────────────────────────────────────────────────────

    @staticmethod
    def get_user(org_id, user_id):
        validate_org(org_id)
        """
        Fetch full user profile — personal + education + skill + profile_completion.
        Returns dict of all sections.
        Raises AppException if user not found.
        """

        try:
            user = User.objects.prefetch_related(
                "personal_profile__department",
                "personal_profile__designation",
                "role",
            ).get(id=user_id, organization_id=org_id, is_deleted=False)
        except User.DoesNotExist:
            raise AppException(UserCodes.NotFound.USER_NOT_FOUND)

        profile = user.personal_profile.first()
        personal_data = {
            "employee_id": profile.employee_id if profile else None,
            "first_name": user.first_name,
            "last_name": user.last_name,
            "email": user.email,
            "phone_number": profile.phone_number if profile else None,
            "date_of_birth": str(profile.date_of_birth) if profile and profile.date_of_birth else None,
            "gender": profile.gender if profile else None,
            "department": (
                {"id": str(profile.department.id), "name": profile.department.name}
                if profile and profile.department else None
            ),
            "designation": (
                {"id": str(profile.designation.id), "name": profile.designation.name}
                if profile and profile.designation else None
            ),
            "role": {"id": str(user.role.id), "name": user.role.name} if user.role else None,
            "reporting_to": str(user.reporting_to_id) if user.reporting_to_id else None,
            "reporting_allowed": user.reporting_allowed,
            "hire_date": str(profile.hire_date) if profile and profile.hire_date else None,
            "is_active": user.is_active,
        }

        schools = list(
            EducationProfileSchool.objects.filter(user=user)
            .values("id", "school_name", "passing_year", "marks", "percentage")
        )
        colleges = []
        for c in EducationalProfileCollege.objects.filter(user=user).select_related("university", "degree"):
            colleges.append({
                "id": str(c.id),
                "college_name": c.college_name,
                "university": {"id": str(c.university.id), "name": c.university.name} if c.university else None,
                "custom_university_name": c.custom_university_name,
                "degree": {"id": str(c.degree.id), "name": c.degree.name} if c.degree else None,
                "custom_degree_name": c.custom_degree_name,
                "passing_year": c.passing_year,
                "marks": str(c.marks) if c.marks else None,
                "percentage": str(c.percentage),
            })

        skill_data = {}
        try:
            s = SkillSet.objects.get(user=user)
            skill_data = {
                "primary_skill": s.primary_skill,
                "primary_skill_exp": str(s.primary_skill_exp) if s.primary_skill_exp else None,
                "secondary_skill": s.secondary_skills,
                "other_skills": s.other_skills,
                "total_experience": str(s.total_experience) if s.total_experience else None,
                "current_role": s.current_role,
                "profile_summary": s.profile_summary,
                "linkedin_url": s.linkedin_url,
                "github_url": s.github_url,
                "other_profile_url": s.other_profile_url,
            }
        except SkillSet.DoesNotExist:
            pass

        cert_data = list(
            Certification.objects.filter(user=user)
            .values("id", "certification_name", "year_of_completion")
        )

        education = {"schools": schools, "colleges": colleges}

        # ── Profile completion ─────────────────────────────────────────────────
        profile_completion = UnifiedUserService.calculate_profile_completion(
            personal_data=personal_data,
            education=education,
            skill_data=skill_data,
            cert_data=cert_data,
        )

        return {
            "id": str(user.id),
            "stepper": user.stepper,
            "profile_completion": profile_completion,
            "personal": personal_data,
            "education": education,
            # "skill": {**skill_data, "certifications": cert_data},
            "skill": skill_data
        }

    # ── Update ────────────────────────────────────────────────────────────────

    @staticmethod
    def update_user(org_id, user_id, validated_data, request_user):
        validate_org(org_id)
        """
        Update all user sections. Education is fully replaced when sent.
        Returns summary dict with updated profile_completion.
        Raises AppException if user not found.
        """

        try:
            user = User.objects.get(id=user_id, organization_id=org_id, is_deleted=False)
        except User.DoesNotExist:
            raise AppException(UserCodes.NotFound.USER_NOT_FOUND)

        personal = validated_data.get("personal", {})
        education = validated_data.get("education", {})
        skill = validated_data.get("skill", {})

        with transaction.atomic():
            # ── 1. Update User + PersonalProfile ─────────────────────────────
            if personal:
                if "first_name" in personal:
                    user.first_name = personal["first_name"]
                if "last_name" in personal:
                    user.last_name = personal["last_name"]
                if "reporting_to" in personal:
                    user.reporting_to_id = personal["reporting_to"]
                if "reporting_allowed" in personal:
                    user.reporting_allowed = personal["reporting_allowed"]

                if personal.get("role_id"):
                    role = Role.objects.filter(id=personal["role_id"]).first()
                    if not role:
                        raise AppException(UserCodes.Validation.INVALID_USER_DATA)
                    user.role = role

                user.updated_by = request_user
                user.save()

                profile = user.personal_profile.first()
                if profile:
                    for field in ["employee_id", "phone_number", "gender", "date_of_birth"]:
                        if field in personal:
                            setattr(profile, field, personal[field])
                    if personal.get("department_id"):
                        dept = Department.objects.filter(id=personal["department_id"]).first()
                        if not dept:
                            raise AppException(UserCodes.Validation.INVALID_USER_DATA)
                        profile.department = dept
                    if personal.get("designation_id"):
                        desig = Designation.objects.filter(id=personal["designation_id"]).first()
                        if not desig:
                            raise AppException(UserCodes.Validation.INVALID_USER_DATA)
                        profile.designation = desig
                    profile.updated_by = request_user
                    profile.save()

            # ── 2. Replace Education ──────────────────────────────────────────
            if education:
                EducationProfileSchool.objects.filter(user=user).delete()
                EducationalProfileCollege.objects.filter(user=user).delete()

                for s in education.get("schools", []):
                    EducationProfileSchool.objects.create(
                        user=user,
                        school_name=s["school_name"],
                        passing_year=s["passing_year"],
                        marks=s["marks"],
                        percentage=s["percentage"],
                        created_by=request_user,
                        updated_by=request_user,
                    )

                for c in education.get("colleges", []):
                    EducationalProfileCollege.objects.create(
                        user=user,
                        college_name=c["college_name"],
                        university_id=c.get("university_id"),
                        custom_university_name=c.get("custom_university_name"),
                        degree_id=c.get("degree_id"),
                        custom_degree_name=c.get("custom_degree_name"),
                        passing_year=c["passing_year"],
                        marks=c.get("marks"),
                        percentage=c["percentage"],
                        created_by=request_user,
                        updated_by=request_user,
                    )

            # ── 3. Upsert Skill ───────────────────────────────────────────────
            if skill:
                SkillSet.objects.update_or_create(
                    user=user,
                    defaults={
                        "primary_skill": skill.get("primary_skill"),
                        "primary_skill_exp": skill.get("primary_skill_exp"),
                        "secondary_skills": skill.get("secondary_skill"),
                        "other_skills": skill.get("other_skills"),
                        "total_experience": skill.get("total_experience"),
                        "current_role": skill.get("current_role"),
                        "profile_summary": skill.get("profile_summary"),
                        "linkedin_url": skill.get("linkedin_url"),
                        "github_url": skill.get("github_url"),
                        "other_profile_url": skill.get("other_profile_url"),
                        "updated_by": request_user,
                    }
                )
                Certification.objects.filter(user=user).delete()
                for cert in skill.get("certifications", []):
                    Certification.objects.create(
                        user=user,
                        certification_name=cert["certification_name"],
                        year_of_completion=cert["year_of_completion"],
                        created_by=request_user,
                        updated_by=request_user,
                    )

        # ── Advance stepper — never go backwards ──────────────────────────────
        if skill and user.stepper < 4:
            user.stepper = 4
        elif education and user.stepper < 3:
            user.stepper = 3
        elif personal and user.stepper < 2:
            user.stepper = 2
        user.save(update_fields=["stepper"])

        logger.info(
            "Updated user id=%s org=%s sections=%s",
            user_id,
            org_id,
            {"personal": bool(personal), "education": bool(education), "skill": bool(skill)},
        )

        # ── Re-fetch updated state for completion calculation ─────────────────
        updated_user = User.objects.prefetch_related(
            "personal_profile__department",
            "personal_profile__designation",
            "role",
        ).get(id=user_id)

        updated_profile = updated_user.personal_profile.first()
        updated_personal_data = {
            "employee_id": updated_profile.employee_id if updated_profile else None,
            "first_name": updated_user.first_name,
            "last_name": updated_user.last_name,
            "email": updated_user.email,
            "phone_number": updated_profile.phone_number if updated_profile else None,
            "date_of_birth": updated_profile.date_of_birth if updated_profile else None,
            "gender": updated_profile.gender if updated_profile else None,
            "department": updated_profile.department if updated_profile else None,
            "designation": updated_profile.designation if updated_profile else None,
            "role": updated_user.role,
        }
        updated_education = {
            "schools": list(EducationProfileSchool.objects.filter(user=updated_user)),
            "colleges": list(EducationalProfileCollege.objects.filter(user=updated_user)),
        }
        updated_skill_data = {}
        updated_cert_data = []
        try:
            s = SkillSet.objects.get(user=updated_user)
            updated_skill_data = {
                "primary_skill": s.primary_skill,
                "total_experience": s.total_experience,
                "profile_summary": s.profile_summary,
                "linkedin_url": s.linkedin_url,
                
            }
            updated_cert_data = list(Certification.objects.filter(user=updated_user))
        except SkillSet.DoesNotExist:
            pass

        profile_completion = UnifiedUserService.calculate_profile_completion(
            personal_data=updated_personal_data,
            education=updated_education,
            skill_data=updated_skill_data,
            cert_data=updated_cert_data,
        )

        return {
            "user_id": str(user.id),
            "name": f"{user.first_name} {user.last_name}",
            "stepper": user.stepper,
            "profile_completion": profile_completion,
            "sections_updated": {
                "personal": bool(personal),
                "education": bool(education),
                "skill": bool(skill),
            },
        }

    # ── Delete ────────────────────────────────────────────────────────────────

    @staticmethod
    def delete_user(org_id, user_id, request_user):
        validate_org(org_id)
        """
        Soft-delete a user.
        Raises AppException if user not found.
        """
        if str(request_user.id) == str(user_id):
            raise AppException(UserCodes.Validation.CANNOT_DELETE_SELF)

        try:
            user = User.objects.get(id=user_id, organization_id=org_id, is_deleted=False)
        except User.DoesNotExist:
            raise AppException(UserCodes.NotFound.USER_NOT_FOUND)

        user.is_deleted = True
        user.is_active = False
        user.updated_by = request_user
        user.save()

        logger.info("Soft-deleted user id=%s org=%s by user=%s", user_id, org_id, request_user.id)
        return {"user_id": str(user.id)}