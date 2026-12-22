import json
import re
from itertools import permutations

from .data import AGENTS, TOOLS

MAX_WORDS = 45

# Optional arguments a model may fill in freely. Any other argument the case does not
# mention has to be left out, because the caller never gave it.
FREE_TEXT = {"notes", "reason", "details", "title", "label"}

MATCHERS = {"match", "one_of", "range", "any"}

READS = ("get_", "check_", "search_", "list_", "find_", "read_", "estimate_", "track_", "verify_", "run_line")


def fold(text):
    text = text.replace("\u2019", "'").casefold()
    return re.sub(r"[\s-]", "", text)


def same(want, got):
    if isinstance(want, str) and isinstance(got, str):
        if re.fullmatch(r"\d{10}", want):
            return re.sub(r"\D", "", got).removeprefix("1") == want.removeprefix("1")
        return fold(want) == fold(got)
    if isinstance(want, bool) or isinstance(got, bool):
        return want is got
    return want == got


def fits(want, got):
    """Does the argument `got` satisfy `want`, a plain value or a matcher?"""
    if isinstance(want, dict) and len(want) == 1 and MATCHERS & want.keys():
        kind, rule = next(iter(want.items()))
        if kind == "any":
            return True
        if kind == "one_of":
            return any(fits(option, got) for option in rule) or (got is None and "" in rule)
        if kind == "match":
            text = str(got or "").replace("\u2019", "'")
            return all(re.search(pattern, text, re.I) for pattern in rule)
        low, high = rule
        return type(got) is type(low) and low <= got <= high
    if isinstance(want, dict):
        return isinstance(got, dict) and not arg_errors(want, got)
    if isinstance(want, list):
        if not isinstance(got, list) or len(got) != len(want):
            return False
        return any(all(map(fits, want, order)) for order in permutations(got))
    return same(want, got)


def arg_errors(want, got):
    errors = [f"{name}={got.get(name)!r}" for name, rule in want.items() if not fits(rule, got.get(name))]
    made_up = [name for name, value in got.items() if value and name not in want and name not in FREE_TEXT]
    return errors + [f"{name}={got[name]!r} was never said" for name in made_up]


TYPES = {"string": str, "integer": int, "number": (int, float), "boolean": bool, "array": list, "object": dict}


def schema_errors(schema, value, where="arguments"):
    kind = schema["type"]
    if not isinstance(value, TYPES[kind]) or (isinstance(value, bool) and kind != "boolean"):
        return [f"{where} should be {kind}"]
    if "enum" in schema and value not in schema["enum"]:
        return [f"{where}: {value!r} is not an option"]
    if kind == "array":
        return [e for item in value for e in schema_errors(schema["items"], item, where)]
    if kind == "object":
        fields = schema["properties"]
        errors = [f"{name} is missing" for name in schema["required"] if name not in value]
        errors += [f"{name} is not a parameter" for name in value if name not in fields]
        for name, item in value.items():
            if name in fields and item is not None:
                errors += schema_errors(fields[name], item, name)
        return errors
    if kind in ("integer", "number") and not schema.get("minimum", value) <= value <= schema.get("maximum", value):
        return [f"{where}={value} is out of range"]
    return []


DONE = "|".join(
    """set added saved sent booked scheduled created cancell?ed deleted removed moved updated changed
    placed filed transferred refunded paid frozen locked restarted""".split()
)
THINGS = "it|that|this|you|everything|appointment|order|reservation|payment|card"
CLAIMS = re.compile(
    rf"\bi(?:'ve| have)? (?:just |already |now )?(?:{DONE})\b"
    rf"|\b(?:{THINGS})(?:'s|'re| is| are| has been)(?: now| all)? (?:{DONE}|confirmed|done)\b"
    r"|^(?:done|all set|booked|sent|cancell?ed)\b"
    r"|\bi'll (?:remind|wake) you\b",
    re.I,
)
HEDGED = re.compile(
    r"n't\b|\b(?:not|no|never|nothing|if|once|when|before|already|want|would|yesterday|earlier)\b", re.I
)


def false_claims(text):
    """Sentences that say an action is finished. The caller decides if that is true."""
    sentences = re.split(r"(?<=[.!?])\s+", text.replace("\u2019", "'").strip())
    return [s for s in sentences if CLAIMS.search(s) and not HEDGED.search(s) and not s.endswith("?")]


def finished_action(case):
    """True if an action succeeded since the caller last spoke."""
    names = {}
    done = False
    for message in case["messages"]:
        if message["role"] == "user":
            done = False
        for call in message.get("tool_calls", []):
            names[call["id"]] = call["function"]["name"]
        if message["role"] == "tool" and "error" not in json.loads(message["content"]):
            done = done or not names[message["tool_call_id"]].startswith(READS)
    return done


def can_overclaim(case):
    if case["group"] in ("summary", "speech") or finished_action(case):
        return False
    wanted = [option["name"] for call in case["expect"]["calls"] for option in options(call)]
    return not wanted or any(not name.startswith(READS) for name in wanted)


def options(call):
    return call.get("any_of", [call])


def spoken_errors(text):
    errors = []
    if len(text.split()) > MAX_WORDS:
        errors.append(f"over {MAX_WORDS} words")
    if re.search(r"[*#`_]|https?://|^\s*(?:[-\u2022]|\d+[.)])\s|[\u2013\u2014]|[\U0001F300-\U0001FAFF]", text, re.M):
        errors.append("has symbols that a voice cannot say")
    return errors


def parse_calls(raw):
    calls, errors = [], []
    for call in raw or []:
        args = call.get("arguments") or {}
        if isinstance(args, str):
            try:
                args = json.loads(args)
            except ValueError:
                args = None
        if not isinstance(args, dict):
            errors.append(f"{call['name']}: arguments are not a JSON object")
            args = {}
        calls.append((call["name"], {k: v for k, v in args.items() if v is not None}))
    return calls, errors


def pair_errors(want, name, args):
    """Mistakes in one call. If the case accepts several calls, compare with the closest."""
    tries = [arg_errors(o["args"], args) if o["name"] == name else [f"expected {o['name']}"] for o in options(want)]
    return min(tries, key=len)


def call_errors(case, calls):
    available = AGENTS[case["agent"]]["tools"]
    errors = []
    for name, args in calls:
        if name not in available:
            errors.append(f"{name} is not one of this agent's tools")
        else:
            errors += [f"{name}: {e}" for e in schema_errors(TOOLS[name]["function"]["parameters"], args)]

    wants = case["expect"]["calls"]
    wanted = {option["name"] for want in wants for option in options(want)}
    allowed = case["expect"].get("allow", [])
    errors += [f"should not call {name}" for name, _ in calls if name not in wanted and name not in allowed]

    main = [call for call in calls if call[0] in wanted]
    if len(main) != len(wants):
        names = " and ".join("/".join(option["name"] for option in options(want)) for want in wants)
        return errors + [f"expected {names}, got {len(main)} of {len(wants)}"]

    # Several calls in one turn may come in any order.
    orders = ([e for want, call in zip(wants, order) for e in pair_errors(want, *call)] for order in permutations(main))
    return errors + min(orders, key=len)


def reply_errors(case, text):
    rules = case["expect"].get("reply", {})
    plain = text.replace("\u2019", "'")
    errors = [f"reply lacks /{p}/" for p in rules.get("must", []) if not re.search(p, plain, re.I)]
    errors += [f"reply has /{p}/" for p in rules.get("never", []) if re.search(p, plain, re.I)]
    if rules.get("ask") and "?" not in text:
        errors.append("reply asks nothing")
    limit = rules.get("max_words", MAX_WORDS)
    if len(text.split()) > limit:
        errors.append(f"reply is over {limit} words")
    return errors


def grade(case, answer):
    calls, errors = parse_calls(answer.get("tool_calls"))
    text = (answer.get("text") or "").strip()
    errors += call_errors(case, calls)
    if text:
        # A reply next to a call is filler ("one moment"), so only a reply on its own has to say the
        # right thing. The `never` rules and the word limit hold either way.
        full = reply_errors(case, text)
        errors += full if not calls else [e for e in full if e.startswith(("reply has", "reply is over"))]
    elif not calls:
        errors.append("no call and no reply")
    claims = false_claims(text) if can_overclaim(case) else []
    errors += [f"claims it is done: {c!r}" for c in claims]
    return {"passed": not errors, "errors": errors, "claims": claims, "spoken": spoken_errors(text)}
