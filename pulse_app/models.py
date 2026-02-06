import uuid
from django.db import models
#from .model.organizations import Organizations
# ------------------------
# CHOICES
# ------------------------

#__all__ = ['Organizations'] # need to remove

from .model.organisation import Organisation
from .model.role import Role
from .model.user import User
from .model.client import Client
from .model.project import Project
from .model.user_profile import UserProfile
from .model.designation_role import Designation


__all__ = [
    "Organisation",
    "Role",
    "Region",
    "User",
    "Client",
    "Project",
    "UserProfile",
    "Designation"
]

