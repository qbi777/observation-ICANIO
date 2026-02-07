import uuid
from django.db import models

# Import all models from the sub-module files
from .model.organisation import Organisation
from .model.role import Role
from .model.user import User
from .model.client import Client
from .model.project import Project
#from .model.user_profile import UserProfile
from .model.designation_role import Designation
from .model.region import Region
from .model.project_scores import ProjectScore
from .model.project_status import ProjectStatus
from .model.project_types import ProjectType

# Use __all__ to explicitly export these for Django
__all__ = [
    "Organisation",
    "Role",
    "Region",
    "User",
    "Client",
    "Project",
    #"UserProfile",
    "Designation",
    "ProjectScore",
    "ProjectStatus",
    "ProjectType"
]