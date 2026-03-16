import uuid
from django.db import models


# Import all models from the sub-module files
from .model.organisation import Organisation
from .model.role import Role
from .model.user import User
from .model.client import Client
from .model.project import Project
from .model.designation_role import Designation
from .model.region import Region
from .model.project_status import ProjectStatus
from .model.project_types import ProjectType
from .model.personal_profile import PersonalProfile
from .model.educational_profile import EducationalProfileCollege,EducationProfileSchool
from .model.skill_profile import SkillSet,Certification
from .model.experience_profile import ExperienceProfile
from .model.intern_designation_role import InternDesignationRole
from .model.project_assignment import ProjectAssignment
from .model.project_resource_requirements import ProjectResourceRequirement
from .model.project_assignment_extension import ProjectAssignmentExtension
from .model import department
from .model.tech_weightage import TechWeightage
from .model.university import University
from .model.degree import Degree
from .model.project_consolidation import ProjectConsolidation

# Use __all__ to explicitly export these for Django

__all__ = [
    "Organisation",
    "Role",
    "Region",
    "User",
    "PersonalProfile",
    "EducationalProfileCollege",
    "EducationProfileSchool",
    "SkillSet",
    "Certification",
    "ExperienceProfile",
    "Client",
    "Project",
    "Designation",
    "InternDesignationRole",
    "ProjectAssignment",
    "ProjectResourceRequirement",
    "ProjectStatus",
    "ProjectType",
    "department",
    "ProjectAssignmentExtension",
    "TechWeightage",
    "ProjectConsolidation",
]
