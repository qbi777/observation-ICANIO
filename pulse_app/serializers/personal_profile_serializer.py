from rest_framework import serializers
from django.db import transaction
from datetime import date
from pulse_app.model import (
    User,
    PersonalProfile,
    Role,
    Department,
    Designation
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

    # ✅ Email validation
    def validate_email(self, value):
        if User.objects.filter(email=value).exists():
            raise serializers.ValidationError("User with this email already exists.")
        return value

    def create(self, validated_data):

        request = self.context["request"]
        org_id = self.context["org_id"]
        logged_in_user = request.user

        with transaction.atomic():

            # ✅ Validate Role
            try:
                role = Role.objects.get(id=validated_data["role_id"])
            except Role.DoesNotExist:
                raise serializers.ValidationError({"role_id": "Invalid role ID"})

            # ✅ Validate Department
            try:
                department = Department.objects.get(id=validated_data["department_id"])
            except Department.DoesNotExist:
                raise serializers.ValidationError({"department_id": "Invalid department ID"})

            # ✅ Validate Designation
            try:
                designation = Designation.objects.get(id=validated_data["designation_id"])
            except Designation.DoesNotExist:
                raise serializers.ValidationError({"designation_id": "Invalid designation ID"})

            # ✅ Create User
            new_user = User.objects.create(
                first_name=validated_data["first_name"],
                last_name=validated_data["last_name"],
                email=validated_data["email"],
                organization_id=org_id,
                role=role,
                reporting_to_id=validated_data.get("reporting_to"),
                reporting_allowed=validated_data["reporting_allowed"],
                created_by=logged_in_user
            )

            # ✅ Create Personal Profile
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
