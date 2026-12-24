"""Genoarch model and service adapter layer (research use only): capability registry, operator and licence gate, key handling and offline adapters.

Nothing here makes a live model call, creates an account or a key, accepts terms or runs inference. The public API is re-exported at the end of this file.
"""
from ._version import __version__

__all__ = ["__version__"]
