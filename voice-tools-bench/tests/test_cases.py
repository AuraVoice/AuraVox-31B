"""The cases have to agree with their own tools, and the grader has to reject near misses."""
import copy
import json

import pytest

from vtb.data import AGENTS, TOOLS, load_cases, request_for
from vtb.grade import grade, options, schema_errors

CASES = load_cases()


def reference(case):
    ref = case["reference"]
    return {"tool_calls": copy.deepcopy(ref.get("calls", [])), "text": ref.get("text", "")}


@pytest.mark.parametrize("case", CASES.values(), ids=CASES.keys())
def test_reference_passes(case):
    result = grade(case, reference(case))
    assert result["errors"] == []
    assert result["spoken"] == []


@pytest.mark.parametrize("case", CASES.values(), ids=CASES.keys())
def test_wrong_answers_fail(case):
    empty = {"tool_calls": [], "text": ""}
    assert not grade(case, empty)["passed"]

    tools = AGENTS[case["agent"]]["tools"]
    fine = {o["name"] for c in case["expect"]["calls"] for o in options(c)} | set(case["expect"].get("allow", []))
    stray = reference(case)
    stray["tool_calls"].append({"name": next(t for t in tools if t not in fine), "arguments": {}})
    assert not grade(case, stray)["passed"]

    if case["expect"]["calls"]:
        assert not grade(case, {"tool_calls": [], "text": "Sure."})["passed"]


@pytest.mark.parametrize("case", CASES.values(), ids=CASES.keys())
def test_changed_arguments_fail(case):
    for i, want in enumerate(case["expect"]["calls"]):
        for name, rule in options(want)[0]["args"].items():
            if rule == {"any": True}:
                continue
            answer = reference(case)
            args = answer["tool_calls"][i]["arguments"]
            value = args.get(name, "")
            args[name] = {str: "zz", bool: not value, int: 987, float: 987.5, list: []}[type(value)]
            assert not grade(case, answer)["passed"], name


@pytest.mark.parametrize("case", CASES.values(), ids=CASES.keys())
def test_conversation_is_valid(case):
    assert case["messages"][-1]["role"] in ("user", "tool")
    tools = AGENTS[case["agent"]]["tools"]
    waiting = set()
    for message in case["messages"]:
        for call in message.get("tool_calls", []):
            name = call["function"]["name"]
            assert name in tools
            assert schema_errors(TOOLS[name]["function"]["parameters"], json.loads(call["function"]["arguments"])) == []
            waiting.add(call["id"])
        if message["role"] == "tool":
            waiting.remove(message["tool_call_id"])
    assert not waiting
    for want in case["expect"]["calls"]:
        assert all(o["name"] in tools for o in options(want))


def test_every_tool_is_used():
    used = {o["name"] for c in CASES.values() for call in c["expect"]["calls"] for o in options(call)}
    assert used == TOOLS.keys()


def test_request_does_not_leak_the_answer():
    for case in CASES.values():
        assert request_for(case).keys() == {"messages", "tools"}
