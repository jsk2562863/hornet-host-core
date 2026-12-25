"""Core local file/project service for Hornet.

This package is a standalone companion component.  It intentionally contains
no optional AI or music-processing tools; those remain separate integrations.
"""

from .version import API_VERSION, HOST_NAME, HOST_VERSION

__all__ = ["API_VERSION", "HOST_NAME", "HOST_VERSION"]
