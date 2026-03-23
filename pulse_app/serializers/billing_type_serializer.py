from rest_framework import serializers
from pulse_app.model import BillingType

class BillingTypeSerializer(serializers.Serializer):

    billing_type = serializers.CharField(max_length=50)

    def validate_billing_type(self, value):
        value = value.strip().lower()
        org_id = self.context.get("org_id")

        if BillingType.objects.filter(
            billing_type__iexact=value,
            is_deleted=False
        ).exists():
            raise serializers.ValidationError("Billing type already exists")

        return value