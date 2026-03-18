from pulse_app.model import BillingType
from django.shortcuts import get_object_or_404

class BillingTypeService:

    @staticmethod
    def create_billing_type(data, user_id):
        return BillingType.objects.create(
            billing_type=data["billing_type"],
            created_by_id=user_id
        )

    @staticmethod
    def update_billing_type(instance, data, user_id):
        instance.billing_type = data["billing_type"]
        instance.modified_by_id = user_id
        instance.save()
        return instance

    @staticmethod
    def delete_billing_type(billing_type_id):
        obj = get_object_or_404(BillingType, id=billing_type_id, is_deleted=False)
        obj.is_deleted = True
        obj.save()
        return obj

    @staticmethod
    def get_dropdown():
        return BillingType.objects.filter(is_deleted=False).values("id", "billing_type")