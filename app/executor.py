"""
EXECUTION STEP.

Takes the DocumentPlan produced by the planner and generates full content for
every section. This is a deliberately SEPARATE LLM call from planning, which
is what makes this a multi-step agent rather than a single prompt-to-doc
script: the agent first decides *what* to do (plan), then *does it*
(generate), then a third, non-LLM step renders the artifact (docx_generator).

Falls back to deterministic template content if the LLM path is unavailable,
mirroring planner.py's fallback strategy so the whole pipeline degrades
gracefully end to end.
"""
import logging
from typing import Tuple

from app.schemas import DocumentPlan, DocumentContent, Section
from app.llm_client import call_llm_json

logger = logging.getLogger("agent.executor")

CONTENT_SYSTEM_PROMPT = """You are an autonomous content-generation agent. You will be \
given a document title, document type, the original user request, and a section \
outline that was already decided in a prior planning step. Your job is to write \
professional, realistic, well-structured content for EACH section.

Rules:
- Use mock/realistic placeholder data where specifics weren't given (dates, names, \
numbers) -- never leave a section vague or empty.
- Keep tone professional and appropriate to a real business document.
- For sections that suit bullet points (risks, action items, requirements, etc.) \
populate the "bullets" list; otherwise write prose in "content" (bullets can be empty).
- Do not repeat the same content across sections.

Respond ONLY with a JSON object, no markdown fences, no commentary, in this exact shape:
{
  "title": "string",
  "sections": [
    {"heading": "string", "content": "string", "bullets": ["string", "..."]}
  ]
}
Include exactly one object per heading given in the outline, in the same order.
"""


def _rule_based_content(plan: DocumentPlan, request_text: str) -> DocumentContent:
    """Deterministic fallback: generic-but-coherent content per section heading."""
    sections = []
    for heading in plan.section_outline:
        content = (
            f"This section ({heading}) was generated using a rule-based template "
            f"because no LLM was available for this run. In a live run, this would "
            f"contain content tailored to the request: \"{request_text.strip()[:200]}\"."
        )
        bullets = []
        lower = heading.lower()
        if any(k in lower for k in ["risk", "action item", "requirement", "milestone", "next step"]):
            bullets = [
                f"Sample {heading.lower()} item 1 (mock data)",
                f"Sample {heading.lower()} item 2 (mock data)",
                f"Sample {heading.lower()} item 3 (mock data)",
            ]
            content = ""
        sections.append(Section(heading=heading, content=content, bullets=bullets))

    return DocumentContent(title=plan.title, sections=sections)


def generate_content(plan: DocumentPlan, request_text: str) -> Tuple[DocumentContent, str]:
    """
    Returns (content, source) where source is "llm" or "fallback_rule_based".
    """
    user_prompt = (
        f"Original user request:\n{request_text}\n\n"
        f"Document type: {plan.document_type}\n"
        f"Title: {plan.title}\n"
        f"Section outline (write content for each, in order):\n"
        + "\n".join(f"- {h}" for h in plan.section_outline)
    )

    llm_result = call_llm_json(system_prompt=CONTENT_SYSTEM_PROMPT, user_prompt=user_prompt)

    if llm_result:
        try:
            sections = [
                Section(
                    heading=s["heading"],
                    content=s.get("content", ""),
                    bullets=s.get("bullets", []),
                )
                for s in llm_result["sections"]
            ]
            if sections:
                return DocumentContent(title=llm_result.get("title", plan.title), sections=sections), "llm"
        except (KeyError, TypeError) as exc:
            logger.warning("LLM content JSON malformed (%s); falling back.", exc)

    return _rule_based_content(plan, request_text), "fallback_rule_based"
