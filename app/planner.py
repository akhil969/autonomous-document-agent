"""
PLANNING STEP.

Takes the raw natural-language request and produces a DocumentPlan:
  - what kind of document this should be
  - a title
  - a self-generated task/TODO list (this is the "autonomous planning" the
    assignment asks for -- the agent decides its own steps, we don't
    hardcode them per request)
  - a section outline
  - explicit assumptions when the request is ambiguous or missing info

Tries the LLM first; falls back to a deterministic rule-based planner if the
LLM path is unavailable (see llm_client.call_llm_json for why).
"""
import logging
from typing import Tuple

from app.schemas import DocumentPlan
from app.llm_client import call_llm_json

logger = logging.getLogger("agent.planner")

PLANNER_SYSTEM_PROMPT = """You are an autonomous planning agent for a document-generation \
service. Given a user's natural language request, decide:
1. What type of business document best fits (proposal, meeting minutes, project plan, \
business report, technical design, SOP, product specification, or similar).
2. A clear title for the document.
3. A self-generated list of 4-7 concrete execution tasks the agent will perform to \
fulfill this request (e.g. "Identify document type", "Draft timeline section", \
"Generate risk assessment", "Compile final document"). These represent YOUR OWN plan.
4. If the request is ambiguous, incomplete, or has conflicting requirements, list the \
reasonable assumptions you are making to proceed (empty list if the request is fully clear).
5. A section outline: 4-7 section headings appropriate for this document type.

Respond ONLY with a JSON object, no markdown fences, no commentary, in this exact shape:
{
  "document_type": "string",
  "title": "string",
  "tasks": ["string", "..."],
  "assumptions": ["string", "..."],
  "section_outline": ["string", "..."]
}
"""


def _rule_based_plan(request_text: str) -> DocumentPlan:
    """
    Deterministic fallback planner. Uses keyword heuristics to pick a
    document type and a sensible generic outline, and is explicit about the
    assumptions it had to make since it has no real language understanding.
    This guarantees the API always returns *something* usable even with
    zero LLM availability.
    """
    text = request_text.lower()

    keyword_map = [
        (["meeting", "minutes", "attendees", "agenda"], "Meeting Minutes",
         ["Attendees & Context", "Agenda Items", "Discussion Summary", "Decisions Made", "Action Items", "Next Steps"]),
        (["proposal", "pitch", "quote", "bid"], "Business Proposal",
         ["Executive Summary", "Problem Statement", "Proposed Solution", "Scope of Work", "Timeline", "Pricing", "Next Steps"]),
        (["project plan", "roadmap", "milestones", "sprint"], "Project Plan",
         ["Objective", "Scope", "Timeline & Milestones", "Resource Plan", "Risks & Mitigations", "Success Criteria"]),
        (["sop", "standard operating procedure", "process", "runbook"], "Standard Operating Procedure",
         ["Purpose", "Scope", "Roles & Responsibilities", "Procedure Steps", "Exceptions", "Revision History"]),
        (["design", "architecture", "technical spec", "system design"], "Technical Design Document",
         ["Overview", "Goals & Non-Goals", "Proposed Architecture", "Data Model", "Risks & Tradeoffs", "Rollout Plan"]),
        (["product spec", "requirements", "feature spec", "prd"], "Product Specification",
         ["Overview", "Problem & Motivation", "User Stories", "Functional Requirements", "Non-Functional Requirements", "Open Questions"]),
        (["report", "summary", "analysis", "findings"], "Business Report",
         ["Executive Summary", "Background", "Key Findings", "Analysis", "Recommendations", "Conclusion"]),
    ]

    document_type = "Business Report"
    section_outline = ["Executive Summary", "Background", "Key Points", "Analysis", "Recommendations", "Conclusion"]
    for keywords, doc_type, sections in keyword_map:
        if any(k in text for k in keywords):
            document_type = doc_type
            section_outline = sections
            break

    assumptions = [
        "No live LLM was available for this run, so a rule-based template was used "
        "instead of free-form language understanding.",
        "Document type was inferred from keywords in the request rather than deep "
        "semantic understanding; please verify it matches your intent.",
    ]
    if len(request_text.split()) < 12:
        assumptions.append(
            "The request was quite brief, so generic industry-standard section "
            "content was used in place of request-specific detail."
        )

    title = request_text.strip().rstrip(".").capitalize()
    if len(title) > 80:
        title = title[:77] + "..."

    tasks = [
        f"Classify request as: {document_type}",
        "Select an appropriate section outline for this document type",
        "Generate section-by-section content (rule-based template)",
        "Assemble and format the final Word document",
        "Return task list, assumptions, and document to caller",
    ]

    return DocumentPlan(
        document_type=document_type,
        title=title or document_type,
        tasks=tasks,
        assumptions=assumptions,
        section_outline=section_outline,
    )


def create_plan(request_text: str) -> Tuple[DocumentPlan, str]:
    """
    Returns (plan, source) where source is "llm" or "fallback_rule_based".
    """
    llm_result = call_llm_json(
        system_prompt=PLANNER_SYSTEM_PROMPT,
        user_prompt=f"User request:\n{request_text}",
    )

    if llm_result:
        try:
            plan = DocumentPlan(
                document_type=llm_result["document_type"],
                title=llm_result["title"],
                tasks=llm_result["tasks"],
                assumptions=llm_result.get("assumptions", []),
                section_outline=llm_result.get("section_outline", []),
            )
            return plan, "llm"
        except (KeyError, TypeError) as exc:
            logger.warning("LLM plan JSON missing expected keys (%s); falling back.", exc)

    return _rule_based_plan(request_text), "fallback_rule_based"
