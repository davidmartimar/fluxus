"""
Text polishing layer.

1. `rules.clean()` — always on: removes hesitation sounds and stuttered words.
   Free, instant, no AI.
2. `Polisher` — optional AI polishing through any OpenAI-compatible chat server,
   local (Ollama, LM Studio, llama.cpp, Jan… auto-detected) or cloud. Falls back to
   the input text on timeout, error, or when the fidelity guard rejects the output.
"""

from src.llm.client import LLMError, LLMServer
from src.llm.polish import PolishResult, Polisher
from src.llm.rules import clean

__all__ = ["LLMError", "LLMServer", "PolishResult", "Polisher", "clean"]
