"""German deadline law as data and a small calculator. No I/O, no AI: the same facts always give the same date."""

from .calendar import STATES
from .engine import Claim, LawError, Receipt, compute
from .rules import RULES

__all__ = ["RULES", "STATES", "Claim", "LawError", "Receipt", "compute"]
