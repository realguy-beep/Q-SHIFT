"""See fake_swap.py: swaps PLAN.json and ATTEMPT.json when the step process imports this module."""
from __future__ import annotations

import fake_study2 as F
import fake_swap as W

W.swap()
step = F.step
