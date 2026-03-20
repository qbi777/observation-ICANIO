from pulse_app.model import BillingType
from pulse_app.utils.exception_handler import AppException

class BillingTypeService:

    @staticmethod
    def get_billing_type(billing_type_id):
        billing_type = BillingType.objects.filter(
            id=billing_type_id,
            is_deleted=False
        ).first()

        if not billing_type:
            raise AppException("Billing type not found")

        return billing_type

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
        instance.save(update_fields=["billing_type", "modified_by"])
        return instance

    @staticmethod
    def delete_billing_type(instance, user_id):
        instance.is_deleted = True
        instance.modified_by_id = user_id
        instance.save(update_fields=["is_deleted", "modified_by"])
        return instance

    @staticmethod
    def get_dropdown():
        return BillingType.objects.filter(
            is_deleted=False
        ).values("id", "billing_type")