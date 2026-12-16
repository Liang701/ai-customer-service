import math
import os
from dataclasses import dataclass, field
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[1]
load_dotenv(ROOT / ".env", encoding="utf-8-sig")


def seconds(name: str, limit: float) -> float:
    value = float(os.getenv(name, str(limit)))
    if not math.isfinite(value) or value <= 0:
        raise ValueError(name)
    return min(limit, value)


@dataclass(frozen=True)
class ModelSettings:
    provider: str
    model: str
    base_url: str
    timeout: float
    budget: float
    scenario: str
    api_key: str = field(repr=False)

    @classmethod
    def load(cls) -> "ModelSettings":
        return cls(
            os.getenv("LLM_PROVIDER", "mock"),
            os.getenv("LLM_MODEL", ""),
            os.getenv("LLM_BASE_URL", ""),
            seconds("LLM_TIMEOUT_SECONDS", 8),
            seconds("LLM_TOTAL_TIMEOUT_SECONDS", 18),
            os.getenv("MOCK_SCENARIO", "normal"),
            os.getenv("LLM_API_KEY", ""),
        )
