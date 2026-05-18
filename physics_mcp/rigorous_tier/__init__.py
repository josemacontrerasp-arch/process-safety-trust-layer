"""Rigorous tier: defers to BOBPROMPTER's DWSIM MCP server over stdio."""

from .dwsim_adapter import (
    DwsimAdapter,
    DwsimAdapterError,
    RigorousResult,
    rigorous_setpoint_change,
)

__all__ = [
    "DwsimAdapter",
    "DwsimAdapterError",
    "RigorousResult",
    "rigorous_setpoint_change",
]
