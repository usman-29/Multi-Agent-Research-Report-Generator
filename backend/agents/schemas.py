from enum import Enum

from pydantic import BaseModel, Field


class SubtaskType(str, Enum):
    WEB_RESEARCH = "web_research"
    DOCUMENT_ANALYSIS = "document_analysis"
    SYNTHESIS = "synthesis"


class Subtask(BaseModel):
    id: str
    description: str
    type: SubtaskType
    search_query: str | None = None


class SubtaskList(BaseModel):
    subtasks: list[Subtask] = Field(min_length=1, max_length=7)


class AnalysisOutput(BaseModel):
    analysis: str
    key_insights: list[str]
    gaps: list[str] = Field(default_factory=list)


class ReportSections(BaseModel):
    executive_summary: str
    findings: str
    analysis: str
    recommendations: str
    references: list[str] = Field(default_factory=list)


class EvaluationOutput(BaseModel):
    score: float = Field(ge=0.0, le=1.0)
    feedback: str
    passed: bool
