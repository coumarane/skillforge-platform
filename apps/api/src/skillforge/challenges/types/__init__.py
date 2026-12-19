"""Phase 1 challenge types."""

from skillforge.challenges.types.phase1 import register_phase1
from skillforge.challenges.types.registry import get, public_projection, register, registered, unregister

register_phase1()

__all__ = ["get", "public_projection", "register", "registered", "unregister"]
