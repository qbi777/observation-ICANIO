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

    def create_superuser(self, email, password=None, **extra_fields):
        extra_fields.setdefault("is_staff", True)
        extra_fields.setdefault("is_superuser", True)
        return self.create_user(email, password, **extra_fields)


# ---------- USER MODEL ----------

class User(AbstractBaseUser, PermissionsMixin):
    # Primary Key
    id = models.UUIDField(
        primary_key=True,
        default=uuid.uuid4,
        editable=False
    )

    # Basic Info
    first_name = models.CharField(max_length=200, help_text="User first name")
    last_name = models.CharField(max_length=200, help_text="User last name")
    email = models.EmailField(max_length=255, unique=True)

    # Relationships
    organization = models.ForeignKey(
        "pulse_app.Organisation",
        on_delete=models.SET_NULL,
        db_column='organization_id',
        related_name="users",
        null=True,
        blank=True
    )
    role = models.ForeignKey(
        "pulse_app.Role",
        on_delete=models.SET_NULL,
        db_column='role_id',
        related_name="users",
        null=True,
        blank=True
    )
    reporting_to = models.ForeignKey(
        "self",
        on_delete=models.SET_NULL,
        db_column='reporting_to',
        null=True,
        blank=True,
        related_name="reportees",
        help_text="Manager / DM"
    )
    reporting_allowed = models.BooleanField(
        default=False,
        help_text="Allow user to be assigned as reporting manager"
    )
    # Status & Flags
    is_active = models.BooleanField(default=True, help_text="Active / Inactive")
    is_staff = models.BooleanField(default=False)
    is_superuser = models.BooleanField(default=False)
    is_firstlogin = models.BooleanField(default=True)
    is_deleted = models.BooleanField(default=False)

    # Audit Timestamps
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    # Audit Users
    created_by = models.ForeignKey(
        "self",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        db_column='created_by_id',
        related_name="user_created"
    )
    updated_by = models.ForeignKey(
        "self",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        db_column='updated_by_id',
        related_name="user_updated"
    )


    stepper = models.IntegerField(default=1, help_text="Stepper value")
    form_status = models.CharField(default='new',max_length=100, null=True, blank=True, help_text="Form status")

    objects = UserManager()

    USERNAME_FIELD = "email"
    REQUIRED_FIELDS = ["first_name", "last_name"]

    class Meta:
        db_table = "users"

    def __str__(self):
        return self.email