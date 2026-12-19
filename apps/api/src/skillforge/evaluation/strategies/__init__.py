"""Scoring strategies."""

from skillforge.evaluation.strategies.phase1 import register_phase1
from skillforge.evaluation.strategies.registry import get, register, registered, unregister

register_phase1()

__all__ = ["get", "register", "registered", "unregister"]
