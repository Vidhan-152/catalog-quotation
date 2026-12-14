"""Compare Ollama models on your own messy lines.  Run:  uv run python scripts_eval.py llama3.1 granite4.2:8b"""
import sys
import time

from app.core.config import get_settings
from app.llm.order_parser import _ask_model

# Add real client lines here with the quantities you expect.
CASES = [
    ("need 13 pieces of 6A switches and 6 pieces of 16A sockets", [13, 6]),
    ("please send 2 double-pole breakers and 1 fan regulator", [2, 1]),
    ("need five 6-module plates and two 3-module plates", [5, 2]),
]

for model in sys.argv[1:] or [get_settings().LLM_MODEL]:
    get_settings().LLM_MODEL = model
    passed, started = 0, time.time()
    for text, expected in CASES:
        try:
            got = [item.quantity for item in _ask_model(text).items]
        except Exception as error:
            got = type(error).__name__
        passed += got == expected
        print(f"  {text!r}: expected {expected}, got {got}")
    print(f"{model}: {passed}/{len(CASES)} in {time.time() - started:.0f}s")
