import re
import json

_ANSWER_RE = re.compile(
    r"\b([A-Ea-e])[)\.]\s*([^\n]+?)(?=\n|$|[A-Ea-e][)\.]\s|\Z)",
    re.IGNORECASE,
)

def extract_answer(text: str):
    if not text:
        return None

    s = text.strip()
    if s.startswith("```"):
        s = re.sub(r'^```[a-zA-Z]*\s*', '', s, count=1)
        s = re.sub(r'\s*```\s*$', '', s)
        s = s.strip()
        text = s

    if s.startswith("{") and s.endswith("}"):
        try:
            obj = json.loads(s)
            if isinstance(obj, dict):
                for k, v in obj.items():
                    if str(k).lower() == "answer":
                        vv = str(v).strip()
                        return vv if vv else None
        except Exception:
            pass

    m = re.search(r'["\']answer["\']\s*:\s*(["\'])', text, re.IGNORECASE)
    if m:
        quote = m.group(1)
        i = m.end()
        chars = []
        esc = False
        while i < len(text):
            c = text[i]
            if esc:
                chars.append(c) # simplified
                esc = False
            elif c == "\\":
                esc = True
            elif c == quote:
                break
            else:
                chars.append(c)
            i += 1
        val = "".join(chars).strip()
        return val if val else None

    m2 = _ANSWER_RE.search(text)
    if m2:
        ans = m2.group(2).strip().rstrip('"} ,')
        return f"{m2.group(1).upper()}) {ans}"

    return None

if __name__ == "__main__":
    print(repr(extract_answer('{"answer": "B) 4"}')))
    print(repr(extract_answer('```json\n{"answer": "B) 4"}\n```')))

