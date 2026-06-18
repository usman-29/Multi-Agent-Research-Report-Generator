from enum import Enum
from typing import Any

from pydantic import BaseModel, Field


class SecurityFlag(str, Enum):
    CLEAN = "CLEAN"
    PII_DETECTED = "PII_DETECTED"
    PROMPT_INJECTION = "PROMPT_INJECTION"
    JAILBREAK_ATTEMPT = "JAILBREAK_ATTEMPT"


class GuardrailReport(BaseModel):
    stage: str = "INPUT"
    flag: SecurityFlag = SecurityFlag.CLEAN
    blocked: bool = False
    matched_patterns: list[str] = Field(default_factory=list)
    redacted_text: str | None = None
    rationale: str | None = None


class AgentTrace(BaseModel):
    agent: str
    action: str
    summary: str
    duration_seconds: float = 0.0
    metadata: dict[str, Any] = Field(default_factory=dict)
    error: str | None = None


class OutputGuardrailReport(BaseModel):
    stage: str = "OUTPUT"
    valid: bool = True
    issues: list[str] = Field(default_factory=list)
    rationale: str | None = None
