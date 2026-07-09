"""
Autonomous Document Agent - FastAPI entrypoint.

POST /agent  {"request": "..."}
  -> Agent workflow:
       1. Validate request (guardrails)            -- schemas.AgentRequest
       2. PLAN: decide doc type, title, task list,
          assumptions, section outline               -- planner.create_plan
       3. EXECUTE: generate full section content      -- executor.generate_content
       4. RENDER: build the .docx file                -- docx_generator.build_docx
       5. Return a meaningful JSON summary + a link
          to download the generated document          -- GET /download/{filename}

Retry & fallback logic lives in llm_client.py and is used transparently by
both the planning and execution steps, so the API degrades gracefully to a
rule-based pipeline instead of failing outright if the LLM is unreachable.
"""
import logging
import os

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from pydantic import ValidationError

from app.schemas import AgentRequest, AgentResponse
from app.planner import create_plan
from app.executor import generate_content
from app.docx_generator import build_docx
from app.config import OUTPUT_DIR

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
logger = logging.getLogger("agent.main")

app = FastAPI(
    title="Autonomous Document Agent",
    description="A small autonomous agent that plans, executes, and produces a polished .docx from a natural language request.",
    version="1.0.0",
)


@app.get("/")
def root():
    return {
        "service": "autonomous-document-agent",
        "status": "ok",
        "endpoints": {
            "POST /agent": "Submit a natural language request; returns task list + docx info",
            "GET /download/{filename}": "Download a previously generated .docx",
            "GET /health": "Health check",
        },
    }


@app.get("/health")
def health():
    return {"status": "healthy"}


@app.post("/agent", response_model=AgentResponse)
def run_agent(payload: AgentRequest):
    request_text = payload.request
    logger.info("Received agent request: %r", request_text[:120])

    try:
        # Step 1: PLAN -- the agent decides its own task list here.
        plan, plan_source = create_plan(request_text)
        logger.info("Plan created via '%s'. Tasks: %s", plan_source, plan.tasks)

        # Step 2: EXECUTE -- the agent works through the plan, generating content.
        content, content_source = generate_content(plan, request_text)
        logger.info("Content generated via '%s' for %d sections.", content_source, len(content.sections))

        # Step 3: RENDER -- deterministic doc assembly.
        docx_path = build_docx(content, plan.document_type)
        docx_filename = os.path.basename(docx_path)
        logger.info("Document rendered at %s", docx_path)

        executed_tasks = plan.tasks + ["Rendered content into a formatted .docx file"]

        return AgentResponse(
            status="success",
            document_type=plan.document_type,
            tasks_executed=executed_tasks,
            assumptions_made=plan.assumptions,
            planning_source=plan_source,
            content_source=content_source,
            message=(
                f"Generated a {plan.document_type.lower()} titled '{content.title}' "
                f"with {len(content.sections)} sections. "
                f"Download it at /download/{docx_filename}."
            ),
            docx_path=docx_path,
            docx_filename=docx_filename,
        )

    except ValidationError as ve:
        raise HTTPException(status_code=422, detail=str(ve))
    except Exception as exc:
        # Error handling & recovery: never leak a raw stack trace to the caller,
        # but log it fully server-side for debugging.
        logger.exception("Unhandled error while running agent")
        raise HTTPException(status_code=500, detail=f"Agent failed to complete the request: {exc}")


@app.get("/download/{filename}")
def download_docx(filename: str):
    # Guard against path traversal since filename comes from the URL.
    safe_name = os.path.basename(filename)
    path = os.path.join(OUTPUT_DIR, safe_name)
    if not os.path.isfile(path):
        raise HTTPException(status_code=404, detail="File not found.")
    return FileResponse(
        path,
        media_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        filename=safe_name,
    )
