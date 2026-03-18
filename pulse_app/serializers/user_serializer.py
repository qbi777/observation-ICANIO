"""
pulse_app/serializers/user_serializer.py

Serializers for user endpoints — validation only, no DB logic.
"""
from rest_framework import serializers
from pulse_app.model.user import User

from pulse_app.model.personal_profile import PersonalProfile

# ── Personal section ──────────────────────────────────────────

class UserPersonalSerializer(serializers.Serializer):
    """Personal section inside unified POST/PUT."""
    employee_id       = serializers.CharField(required=False, allow_blank=True)
    first_name        = serializers.CharField(required=False)
    last_name         = serializers.CharField(required=False)
    email             = serializers.EmailField(required=False)
    phone_number      = serializers.CharField(required=False, allow_blank=True)
    date_of_birth     = serializers.DateField(required=False, allow_null=True)
    gender            = serializers.CharField(required=False, allow_blank=True)
    department_id     = serializers.UUIDField(required=False, allow_null=True)
    designation_id    = serializers.UUIDField(required=False, allow_null=True)
    role_id           = serializers.UUIDField(required=False, allow_null=True)
    reporting_to      = serializers.UUIDField(required=False, allow_null=True)
    reporting_allowed = serializers.BooleanField(required=False)

    def validate_email(self, value):
        """Block duplicate emails; on update exclude the current user."""
        instance_user_id = self.context.get("user_id")
        query_set = User.objects.filter(email=value)
        if instance_user_id:
            query_set = query_set.exclude(id=instance_user_id)
        if query_set.exists():
            raise serializers.ValidationError("User with this email already exists.")
        return value

    def validate_employee_id(self, value):
        """Block duplicate employee_id."""
        if not value:
            return value
        instance_user_id = self.context.get("user_id")
        query_set = PersonalProfile.objects.filter(employee_id=value)
        if instance_user_id:
            query_set = query_set.exclude(user_id=instance_user_id)
        if query_set.exists():
            raise serializers.ValidationError("Employee ID already exists.")
        return value

    def validate_phone_number(self, value):
        """Block duplicate phone numbers."""
        if not value:
            return value
        instance_user_id = self.context.get("user_id")
        query_set = PersonalProfile.objects.filter(phone_number=value)
        if instance_user_id:
            query_set = query_set.exclude(user_id=instance_user_id)
        if query_set.exists():
            raise serializers.ValidationError("Phone number already exists.")
        return value


# ── Education section ─────────────────────────────────────────

class UnifiedSchoolSerializer(serializers.Serializer):
    id           = serializers.UUIDField(required=False, allow_null=True)
    school_name  = serializers.CharField()
    passing_year = serializers.IntegerField()
    marks        = serializers.DecimalField(max_digits=10, decimal_places=2)
    percentage   = serializers.DecimalField(max_digits=5,  decimal_places=2)


class UnifiedCollegeSerializer(serializers.Serializer):
    id                     = serializers.UUIDField(required=False, allow_null=True)
    college_name           = serializers.CharField()
    university_id          = serializers.UUIDField(required=False, allow_null=True)
    custom_university_name = serializers.CharField(required=False, allow_null=True, allow_blank=True)
    degree_id              = serializers.UUIDField(required=False, allow_null=True)
    custom_degree_name     = serializers.CharField(required=False, allow_null=True, allow_blank=True)
    passing_year           = serializers.IntegerField()
    marks                  = serializers.DecimalField(max_digits=10, decimal_places=2, required=False, allow_null=True)
    percentage             = serializers.DecimalField(max_digits=5,  decimal_places=2)

    def validate(self, data):
        if not data.get("university_id") and not data.get("custom_university_name"):
            raise serializers.ValidationError("Provide university_id or custom_university_name.")
        if not data.get("degree_id") and not data.get("custom_degree_name"):
            raise serializers.ValidationError("Provide degree_id or custom_degree_name.")
        return data


class UserEducationSerializer(serializers.Serializer):
    """Education section inside unified POST/PUT."""
    schools  = UnifiedSchoolSerializer(many=True, required=False, default=list)
    colleges = UnifiedCollegeSerializer(many=True, required=False, default=list)


# ── Skill section ─────────────────────────────────────────────

class UnifiedCertificationSerializer(serializers.Serializer):
    id                 = serializers.UUIDField(required=False, allow_null=True)
    certification_name = serializers.CharField()
    year_of_completion = serializers.IntegerField()


class UserSkillSerializer(serializers.Serializer):
    """Skill section inside unified POST/PUT."""
    primary_skill     = serializers.CharField(required=False, allow_blank=True, allow_null=True)
    primary_skill_exp = serializers.DecimalField(max_digits=4, decimal_places=1, required=False, allow_null=True)
    secondary_skill   = serializers.CharField(required=False, allow_blank=True, allow_null=True)
    other_skills      = serializers.CharField(required=False, allow_blank=True, allow_null=True)
    total_experience  = serializers.DecimalField(max_digits=4, decimal_places=1, required=False, allow_null=True,)
    current_role      = serializers.CharField(required=False, allow_blank=True, allow_null=True)
    profile_summary   = serializers.CharField(required=False, allow_blank=True, allow_null=True)
    linkedin_url      = serializers.URLField(required=False, allow_blank=True, allow_null=True)
    github_url        = serializers.URLField(required=False, allow_blank=True, allow_null=True)
    other_profile_url = serializers.URLField(required=False, allow_blank=True, allow_null=True)
    certifications    = UnifiedCertificationSerializer(many=True, required=False, default=list)


# ── Root unified serializer ───────────────────────────────────

class UnifiedUserSerializer(serializers.Serializer):
    """
    Root serializer for POST /user and PUT /user/{id}.
    All three sections are optional — send only what you have.
    """
    personal  = UserPersonalSerializer(required=False)
    education = UserEducationSerializer(required=False)
    skill     = UserSkillSerializer(required=False)

    def validate(self, data):
        if not data:
            raise serializers.ValidationError(
                "At least one section (personal, education, skill) must be provided."
            )
        return data
    
    def validate_phone_number(self, value):
        user_id = self.context.get("user_id")
        existing_user = User.objects.filter(phone_number=value)
        if user_id:
            existing_user = existing_user.exclude(id=user_id)
        if existing_user.exists():
            raise serializers.ValidationError("Phone number already exists.")
        return value


# ── Auth serializers ──────────────────────────────────────────

class VerifyActivationSerializer(serializers.Serializer):
    uid   = serializers.CharField(required=True)
    token = serializers.CharField(required=True)


class SetPasswordSerializer(serializers.Serializer):
    uid = serializers.CharField(required=True)
    password = serializers.CharField(required=True, min_length=6)
    access_token = serializers.CharField(required=True)

    def validate_password(self, value):
        if len(value) < 6:
            raise serializers.ValidationError("Password must be at least 6 characters.")
        return value


# ── Dropdown serializers (kept here, used by dropdown_controller) ─────────────

class ReportingToDropdownSerializer(serializers.Serializer):
    """Read-only dropdown for reporting_to field."""
    id   = serializers.UUIDField()
    name = serializers.SerializerMethodField()

    def get_name(self, obj):
        return f"{obj.first_name} {obj.last_name}"
    

class SimpleDropdownSerializer(serializers.Serializer):
    """Generic id+name dropdown — used for departments, designations, reporting-to, etc."""
    id   = serializers.UUIDField()
    name = serializers.CharField()