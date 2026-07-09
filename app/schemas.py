"""
Pydantic models: request validation (guardrails) + internal data contracts
passed between the planner, executor, and docx generator.
"""
from typing import List, Optional
from pydantic import BaseModel, Field, field_validator

from app.config import MIN_REQUEST_CHARS, MAX_REQUEST_CHARS


class AgentRequest(BaseModel):
    request: str = Field(..., description="Natural language request from the user")

    @field_validator("request")
    @classmethod
    def validate_request(cls, v: str) -> str:
        v = v.strip()
        if len(v) < MIN_REQUEST_CHARS:
            raise ValueError(
                f"Request is too short to act on (min {MIN_REQUEST_CHARS} chars). "
                "Please describe what document you need in a bit more detail."
            )
        if len(v) > MAX_REQUEST_CHARS:
            raise ValueError(f"Request exceeds max length of {MAX_REQUEST_CHARS} chars.")
        return v


class Section(BaseModel):
    heading: str
    content: str = ""
    bullets: List[str] = Field(default_factory=list)


class DocumentPlan(BaseModel):
    """What the planning step decides, before content is written."""
    document_type: str
    title: str
    tasks: List[str]
    assumptions: List[str] = Field(default_factory=list)
    section_outline: List[str] = Field(default_factory=list)  # just headings + intent


class DocumentContent(BaseModel):
    """What the content-generation step produces, ready for docx rendering."""
    title: str
    sections: List[Section]


class AgentResponse(BaseModel):
    status: str
    document_type: str
    tasks_executed: List[str]
    assumptions_made: List[str]
    planning_source: str  # "llm" or "fallback_rule_based"
    content_source: str   # "llm" or "fallback_rule_based"
    message: str
    docx_path: str
    docx_filename: str
