import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent / "data"
DEFAULT_NOW = "Tuesday, January 12, 2027, 2:05 PM"

TOOLS = {t["function"]["name"]: t for t in json.loads((ROOT / "tools.json").read_text("utf-8"))}
AGENTS = json.loads((ROOT / "agents.json").read_text("utf-8"))


def load_cases():
    cases = {}
    for path in sorted((ROOT / "cases").glob("*.jsonl")):
        for line in path.read_text("utf-8").splitlines():
            case = json.loads(line)
            if case["id"] in cases:
                raise ValueError(f"duplicate case id {case['id']} in {path.name}")
            cases[case["id"]] = case
    return cases


def system_prompt(case):
    parts = [AGENTS[case["agent"]]["prompt"], f"It is {case.get('now', DEFAULT_NOW)}."]
    if case.get("context"):
        parts.append(case["context"])
    if case.get("summary"):
        parts.append(f"Summary of the call so far: {case['summary']}")
    return "\n\n".join(parts)


def request_for(case):
    """What a model gets to see. Nothing from `expect` or `reference` goes in here."""
    return {
        "messages": [{"role": "system", "content": system_prompt(case)}, *case["messages"]],
        "tools": [TOOLS[name] for name in AGENTS[case["agent"]]["tools"]],
    }
