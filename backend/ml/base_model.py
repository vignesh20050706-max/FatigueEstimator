"""
Base model interface for fatigue risk prediction.

This abstraction is deliberately ML-ready: any trained scikit-learn model
that implements `predict(features: dict) -> int` (0-4 risk index) can be
swapped in place of RuleBasedFatigueModel without touching the API layer.

Risk index contract (shared across every implementation):
    0 = Insufficient Signal   (input quality too poor to judge)
    1 = Low
    2 = Moderate
    3 = High
    4 = Critical
"""
from abc import ABC, abstractmethod


RISK_LEVELS = ["Insufficient Signal", "Low", "Moderate", "High", "Critical"]


class BaseFatigueModel(ABC):
    """Abstract interface every fatigue model must implement."""

    name: str = "base"
    is_trained: bool = False

    @abstractmethod
    def predict(self, features: dict) -> int:
        """Map a feature dictionary to a risk index 0-4. Must be pure (no side effects)."""
        raise NotImplementedError

    @abstractmethod
    def explain(self, features: dict) -> dict:
        """Return the dominant contributing factors for the last/each prediction."""
        raise NotImplementedError

    def predict_label(self, features: dict) -> str:
        return RISK_LEVELS[self.predict(features)]
