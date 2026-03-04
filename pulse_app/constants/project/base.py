# pulse_app/constants/project/base.py
"""
Base class for all project-domain code classes.
Provides a helper to get the string value from a constant name.
"""


class BaseProjectCodes:

    @classmethod
    def all(cls):
        """Return all code string values defined on this class."""
        return {
            k: v for k, v in vars(cls).items()
            if not k.startswith("_") and isinstance(v, str)
        }