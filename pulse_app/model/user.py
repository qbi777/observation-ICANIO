import uuid
from django.db import models
from django.contrib.auth.models import (
    AbstractBaseUser,
    PermissionsMixin,
    BaseUserManager
)


# ---------- USER MANAGER ----------

class UserManager(BaseUserManager):
    def create_user(self, email, password=None, **extra_fields):
        if not email:
            raise ValueError("Email is required")

        email = self.normalize_email(email)
        user = self.model(email=email, **extra_fields)
        user.set_password(password)
        user.save(using=self._db)
        return user


# ---------- USER MODEL ----------

class User(AbstractBaseUser, PermissionsMixin):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)

    name = models.CharField(max_length=200)

    email = models.EmailField(max_length=255, unique=True)

    organization = models.ForeignKey(
        "pulse_app.Organisation",
        on_delete=models.CASCADE,
        related_name="users",
        null=True,
        blank=True
    )

    role = models.ForeignKey(
        "pulse_app.Role",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="users"
    )

    reporting_allowed = models.BooleanField(default=False)

    reporting_to = models.ForeignKey(
        "self",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="reportees"
    )

    # REQUIRED BY DJANGO ADMIN
    is_active = models.BooleanField(default=True)
    is_staff = models.BooleanField(default=False)   # admin site access
    is_superuser = models.BooleanField(default=False)

    first_login = models.BooleanField(default=True)

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    created_by = models.ForeignKey(
        "self",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="user_created"
    )

    updated_by = models.ForeignKey(
        "self",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="user_updated"
    )

    objects = UserManager()

    USERNAME_FIELD = "email"
    REQUIRED_FIELDS = ["name"]

    class Meta:
        db_table = "users"

    def __str__(self):
        return self.email