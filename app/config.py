"""
Central configuration for the agent service.
All tunables live here so the rest of the code stays clean.
"""
import os
from dotenv import load_dotenv

load_dotenv()

# --- LLM provider settings -------------------------------------------------
# Groq's free tier is OpenAI-compatible, so we just point the base_url there.
# You can swap this out for Gemini / Ollama / LM Studio by changing these
# three values and, if needed, the payload shape in llm_client.py.
GROQ_API_KEY = os.getenv("GROQ_API_KEY", "").strip()
GROQ_BASE_URL = os.getenv("GROQ_BASE_URL", "https://api.groq.com/openai/v1/chat/completions")
GROQ_MODEL = os.getenv("GROQ_MODEL", "llama-3.3-70b-versatile")

# When true (or when no API key is present), the agent skips the network
# call entirely and uses the deterministic rule-based planner instead.
# This lets the whole project run and demo with ZERO API credits.
FORCE_FALLBACK = os.getenv("FORCE_FALLBACK", "false").strip().lower() == "true"

# --- Retry / fallback tuning ------------------------------------------------
MAX_LLM_RETRIES = int(os.getenv("MAX_LLM_RETRIES", "3"))
RETRY_BACKOFF_BASE_SECONDS = float(os.getenv("RETRY_BACKOFF_BASE_SECONDS", "1.0"))
LLM_TIMEOUT_SECONDS = float(os.getenv("LLM_TIMEOUT_SECONDS", "30"))

# --- Request guardrails ------------------------------------------------
MIN_REQUEST_CHARS = 8
MAX_REQUEST_CHARS = 4000

# --- Output ------------------------------------------------------------
OUTPUT_DIR = os.getenv("OUTPUT_DIR", "generated_docs")
