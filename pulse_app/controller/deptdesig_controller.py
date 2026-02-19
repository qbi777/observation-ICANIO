from rest_framework.decorators import api_view, permission_classes
from rest_framework.response import Response
from rest_framework import status
from rest_framework.permissions import IsAuthenticated
from django.shortcuts import get_object_or_404

from pulse_app.model.department import Department
from pulse_app.model.organisation import Organisation
from pulse_app.serializers.deptdesig_serializer import DepartmentDesignationSerializer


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
