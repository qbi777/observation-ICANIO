import uuid
from django.db import models


class Currency(models.Model):
    # Primary Key
    id = models.UUIDField(
        primary_key=True,
        default=uuid.uuid4,
        editable=False
    )

    # Currency Symbol
    symbol = models.CharField(
        max_length=10,
        unique=True,
        help_text="e.g., ₹, $, €"
    )

    class Meta:
        db_table = "currencies"
        ordering = ["symbol"]

    def __str__(self):
        return self.symbol