from rest_framework import serializers
from pulse_app.model.department import Department
from pulse_app.model.designation_role import Designation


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