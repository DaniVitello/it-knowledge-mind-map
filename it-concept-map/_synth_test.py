import asyncio, sys
sys.path.insert(0, ".")
from main.llm_groq import groq_llm, GROQ_KEYS, GROQ_MODEL
print("synthesis keys:", len(GROQ_KEYS), "| model:", GROQ_MODEL, "| heads:", [k[:7] for k in GROQ_KEYS])
try:
    r = asyncio.run(groq_llm("Responde unicamente la palabra: hola"))
    print("SYNTHESIS OK:", repr(r[:120]))
except Exception as e:
    print("SYNTHESIS ERR:", type(e).__name__, str(e)[:250])
