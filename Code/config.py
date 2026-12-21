"""Configuration for Did-He-Split (reads LLM keys from environment variables)."""

import os

# Tesseract path (Windows default install location detected on this machine)
TESSERACT_CMD = os.environ.get(
    "TESSERACT_CMD",
    r"C:\Program Files\Tesseract-OCR\tesseract.exe",
)

# Project paths
PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
WORKBOOK_PATH = os.path.join(PROJECT_ROOT, "DidHeSplit.xlsx")
OUTPUT_DIR = os.path.join(PROJECT_ROOT, "output")


def _load_dotenv(env_path: str) -> None:
    """Load simple KEY=VALUE lines from a local .env file without extra packages."""
    if not os.path.exists(env_path):
        return
    with open(env_path, "r", encoding="utf-8") as f:
        for raw in f:
            line = raw.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, val = line.split("=", 1)
            key = key.strip()
            val = val.strip().strip('"').strip("'")
            if key and key not in os.environ:
                os.environ[key] = val


_load_dotenv(os.path.join(PROJECT_ROOT, ".env"))

# Validation settings
ROUNDING_TOLERANCE = 0.50  # Max allowed difference between (items + tax + service) and total
CURRENCY_SYMBOL = os.environ.get("CURRENCY_SYMBOL", "₹")

# LLM settings (auto-detects whichever key is set in environment)
# Supported: Gemini, OpenAI, Groq (OpenAI-compatible), or local Ollama.
GEMINI_API_KEY = os.environ.get("GEMINI_API_KEY") or os.environ.get("GOOGLE_API_KEY")
OPENAI_API_KEY = os.environ.get("OPENAI_API_KEY")
GROQ_API_KEY = os.environ.get("GROQ_API_KEY")
OLLAMA_HOST = os.environ.get("OLLAMA_HOST")  # e.g. http://localhost:11434

GEMINI_MODEL = os.environ.get("GEMINI_MODEL", "gemini-2.0-flash")
OPENAI_MODEL = os.environ.get("OPENAI_MODEL", "gpt-4o-mini")
GROQ_MODEL = os.environ.get("GROQ_MODEL", "openai/gpt-oss-120b")
OLLAMA_MODEL = os.environ.get("OLLAMA_MODEL", "llama3.2")


def detect_llm_provider() -> str:
    """Return the active LLM provider name, or 'fallback' if none configured."""
    if GEMINI_API_KEY:
        return "gemini"
    if GROQ_API_KEY:
        return "groq"
    if OPENAI_API_KEY:
        return "openai"
    if OLLAMA_HOST:
        return "ollama"
    return "fallback"
