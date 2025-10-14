# test_llm.py — simple smoke test using llm.py
from dotenv import load_dotenv
load_dotenv()

import os, json
from llm import chat_complete, chat_complete_json

def hr(t): print("\n" + "="*10 + " " + t + " " + "="*10)

def main():
    print("Working directory:", os.getcwd())
    print("API_BASE:", os.getenv("LLM_API_BASE", "https://openrouter.ai/api/v1"))
    print("MODEL:", os.getenv("LLM_MODEL", "openai/gpt-4o-mini"))
    print("API_KEY set?:", bool(os.getenv("LLM_API_KEY")))

    # 1) Basic text
    hr("chat_complete()")
    txt = chat_complete(
        "You are helpful. Reply in one short line.",
        "Say: Hello from LumiScan!",
        temperature=0
    )
    print("Raw output:", txt)

    # 2) JSON mode
    hr("chat_complete_json()")
    obj = chat_complete_json(
        "You only output JSON objects.",
        "Return {\"hello\":\"from LumiScan\"}.",
        temperature=0
    )
    print("Parsed JSON:", json.dumps(obj, ensure_ascii=False))

    # 3) Strict JSON mode (raises if not valid JSON)
    hr("chat_complete_json(strict=True)")
    try:
        obj_strict = chat_complete_json(
            "You only output JSON objects.",
            "Return {\"ping\":\"pong\"}.",
            temperature=0,
            strict=True
        )
        print("Parsed JSON (strict):", json.dumps(obj_strict, ensure_ascii=False))
    except Exception as e:
        print("Strict JSON failed:", e)

if __name__ == "__main__":
    main()
