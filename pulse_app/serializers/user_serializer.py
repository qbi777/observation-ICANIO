from rest_framework import serializers
from django.db import transaction
from datetime import date
from pulse_app.model.department import Department
from pulse_app.model.designation_role import Designation
from pulse_app.model.user import User
from pulse_app.model.university import University
from pulse_app.model.degree import Degree
from pulse_app.model import (
    User,
    PersonalProfile,
    Role,
    Department,
    Designation
)
from pulse_app.model.educational_profile import (
    EducationProfileSchool,
    EducationalProfileCollege
)


class PersonalProfileCreateSerializer(serializers.Serializer):

    employee_id = serializers.CharField()
    first_name = serializers.CharField()
    last_name = serializers.CharField()
    email = serializers.EmailField()
    phone_number = serializers.CharField()
    date_of_birth = serializers.DateField()
    gender = serializers.CharField()
    department_id = serializers.UUIDField()
    designation_id = serializers.UUIDField()
    role_id = serializers.UUIDField()
    reporting_to = serializers.UUIDField(required=False, allow_null=True)
    reporting_allowed = serializers.BooleanField()

    # Email validation
    def validate_email(self, value):
        if User.objects.filter(email=value).exists():
            raise serializers.ValidationError("User with this email already exists.")
        return value

    def create(self, validated_data):

        request = self.context["request"]
        org_id = self.context["org_id"]
        logged_in_user = request.user

        with transaction.atomic():

            # Validate Role
            try:
                role = Role.objects.get(id=validated_data["role_id"])
            except Role.DoesNotExist:
                raise serializers.ValidationError({"role_id": "Invalid role ID"})

            # Validate Department
            try:
                department = Department.objects.get(id=validated_data["department_id"])
            except Department.DoesNotExist:
                raise serializers.ValidationError({"department_id": "Invalid department ID"})

            # Validate Designation
            try:
                designation = Designation.objects.get(id=validated_data["designation_id"])
            except Designation.DoesNotExist:
                raise serializers.ValidationError({"designation_id": "Invalid designation ID"})

            # Create User
            new_user = User.objects.create(
                first_name=validated_data["first_name"],
                last_name=validated_data["last_name"],
                email=validated_data["email"],
                organization_id=org_id,
                role=role,
                reporting_to_id=validated_data.get("reporting_to"),
                reporting_allowed=validated_data["reporting_allowed"],
                created_by=logged_in_user,
                is_active=False 
            )
            
            #new_user.set_unusable_password()
            #new_user.save()
            #  Create Personal Profile
            profile = PersonalProfile.objects.create(
                user=new_user,
                employee_id=validated_data["employee_id"],
                phone_number=validated_data["phone_number"],
                gender=validated_data["gender"],
                date_of_birth=validated_data["date_of_birth"],
                department=department,
                designation=designation,
                hire_date=date.today(),
                created_by=logged_in_user
            )

            return new_user, profile
class DesignationSerializer(serializers.ModelSerializer):
    class Meta:
        model = Designation
        fields = ["id", "name"]


class DepartmentDesignationSerializer(serializers.ModelSerializer):
    designation = serializers.SerializerMethodField()

    class Meta:
        model = Department
        fields = ["id", "name", "designation"]

    def get_designation(self, obj):
        org_id = self.context.get("org_id")

        designations = Designation.objects.filter(
            department=obj,
            organisation_id=org_id,
            is_deleted=False
        )

        return DesignationSerializer(designations, many=True).data

class ReportingToDropdownSerializer(serializers.ModelSerializer):
    name = serializers.SerializerMethodField()

    class Meta:
        model = User
        fields = ["id", "name"]

    def get_name(self, obj):
        return f"{obj.first_name} {obj.last_name}"
    
    ######## educational profile #######
    
class UniversityDropdownSerializer(serializers.ModelSerializer):
    class Meta:
        model = University
        fields = ["id", "name"]

class DegreeDropdownSerializer(serializers.ModelSerializer):
    class Meta:
        model = Degree
        fields = ["id", "name"]

class SchoolSerializer(serializers.Serializer):
    school_name = serializers.CharField()
    passing_year = serializers.IntegerField()
    marks = serializers.DecimalField(max_digits=10, decimal_places=2)
    percentage = serializers.DecimalField(max_digits=5, decimal_places=2)


class CollegeSerializer(serializers.Serializer):
    college_name = serializers.CharField()

    university_id = serializers.UUIDField(required=False, allow_null=True)
    custom_university_name = serializers.CharField(required=False, allow_null=True)

    degree_id = serializers.UUIDField(required=False, allow_null=True)
    custom_degree_name = serializers.CharField(required=False, allow_null=True)

    passing_year = serializers.IntegerField()
    marks = serializers.DecimalField(max_digits=10, decimal_places=2)
    percentage = serializers.DecimalField(max_digits=5, decimal_places=2)

    def validate(self, data):
        university = data.get("university_id")
        custom_university = data.get("custom_university_name")

        degree = data.get("degree_id")
        custom_degree = data.get("custom_degree_name")

        if not university and not custom_university:
            raise serializers.ValidationError("University required")

        if not degree and not custom_degree:
            raise serializers.ValidationError("Degree required")

        return data

class EducationProfileSerializer(serializers.Serializer):
    schools = SchoolSerializer(many=True)
    colleges = CollegeSerializer(many=True)
    

# ─────────────────────────────────────────────────────────────
#  UNIFIED USER SERIALIZERS
# ─────────────────────────────────────────────────────────────

# ── Personal ──────────────────────────────────────────────────

class UserPersonalSerializer(serializers.Serializer):
    """Used inside unified POST/PUT for personal section."""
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
        """Only check uniqueness on create (no instance means new user)."""
        instance_user_id = self.context.get("user_id")
        qs = User.objects.filter(email=value)
        if instance_user_id:
            qs = qs.exclude(id=instance_user_id)
        if qs.exists():
            raise serializers.ValidationError("User with this email already exists.")
        return value


# ── Education ─────────────────────────────────────────────────

class UnifiedSchoolSerializer(serializers.Serializer):
    id           = serializers.UUIDField(required=False, allow_null=True)   # present on update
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
    """Used inside unified POST/PUT for education section."""
    schools  = UnifiedSchoolSerializer(many=True, required=False, default=list)
    colleges = UnifiedCollegeSerializer(many=True, required=False, default=list)


# ── Skill ─────────────────────────────────────────────────────

class UnifiedCertificationSerializer(serializers.Serializer):
    id                 = serializers.UUIDField(required=False, allow_null=True)
    certification_name = serializers.CharField()
    year_of_completion = serializers.IntegerField()

class UserSkillSerializer(serializers.Serializer):
    """Used inside unified POST/PUT for skill section."""
    primary_skill     = serializers.CharField(required=False, allow_blank=True, allow_null=True)
    primary_skill_exp = serializers.DecimalField(max_digits=4, decimal_places=1, required=False, allow_null=True)
    secondary_skill   = serializers.CharField(required=False, allow_blank=True, allow_null=True)
    other_skills      = serializers.CharField(required=False, allow_blank=True, allow_null=True)
    total_experience  = serializers.DecimalField(max_digits=4, decimal_places=1, required=False, allow_null=True)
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
            raise serializers.ValidationError("At least one section (personal, education, skill) must be provided.")
        return data
    

class VerifyActivationSerializer(serializers.Serializer):
    uid = serializers.CharField(required=True)
    token = serializers.CharField(required=True)

class SetPasswordSerializer(serializers.Serializer):
    uid = serializers.CharField(required=True)
    password = serializers.CharField(required=True, min_length=8)
    access_token = serializers.CharField(required=True)

    def validate_password(self, value):
        if len(value) < 8:
            raise serializers.ValidationError("Password must be at least 8 characters.")
        return value
    
class CertificationSerializer(serializers.Serializer):
    certification_name = serializers.CharField()
    year_of_completion = serializers.IntegerField()


class SkillProfileSerializer(serializers.Serializer):
    primary_skill     = serializers.CharField(required=False, allow_blank=True, allow_null=True)
    primary_skill_exp = serializers.DecimalField(max_digits=4, decimal_places=1, required=False, allow_null=True)
    secondary_skill   = serializers.CharField(required=False, allow_blank=True, allow_null=True)
    other_skills      = serializers.CharField(required=False, allow_blank=True, allow_null=True)
    total_experience  = serializers.DecimalField(max_digits=4, decimal_places=1, required=False, allow_null=True)
    current_role      = serializers.CharField(required=False, allow_blank=True, allow_null=True)
    profile_summary   = serializers.CharField(required=False, allow_blank=True, allow_null=True)
    linkedin_url      = serializers.URLField(required=False, allow_blank=True, allow_null=True)
    github_url        = serializers.URLField(required=False, allow_blank=True, allow_null=True)
    other_profile_url = serializers.URLField(required=False, allow_blank=True, allow_null=True)
    certifications    = CertificationSerializer(many=True, required=False, default=list)