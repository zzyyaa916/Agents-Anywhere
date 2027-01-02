import asyncio
import json
from types import SimpleNamespace

import pytest

from connector.runtime_protocol.committee import member_target
from connector.runtime_protocol.native_discussion import NativeMember, _codex


def test_native_members_and_bridge_feature():
    provider = SimpleNamespace(model_connection=None)
    entry = SimpleNamespace(status="running", config=SimpleNamespace(values={}), runtime=SimpleNamespace())
    for kind in ("codex", "claude"):
        entry.runtime_type = kind
        assert member_target(entry, provider) == NativeMember(kind)
    entry.runtime_type = "dsh"
    assert member_target(entry, provider) is None
    entry.runtime.committee_text = True
    assert member_target(entry, provider) == NativeMember("dsh")
    entry.status = "stopped"
    assert member_target(entry, provider) is None


class Protocol:
    def __init__(self, old=False, tool=False):
        self.sent = []
        self.stdin = self.stdout = self
        self.events = iter([
            {"id": 1, "result": {"userAgent": "aa/0.120.0" if old else "aa/0.180.0"}},
            {"id": 2, "result": {"thread": {"id": "thread", "ephemeral": True}}},
            {"id": 3, "result": {"turn": {"id": "turn"}}},
            {"method": "item/completed", "params": {"threadId": "thread", "turnId": "turn",
                "item": {"type": "commandExecution" if tool else "agentMessage", "text": "done"}}},
            {"method": "turn/completed", "params": {"threadId": "thread", "turn": {"id": "turn", "status": "completed"}}},
        ])

    def write(self, data):
        self.sent.append(json.loads(data))

    async def drain(self):
        pass

    async def readline(self):
        return json.dumps(next(self.events)).encode()


def test_ephemeral_tool_free_thread_then_reply():
    host = Protocol()
    assert asyncio.run(_codex(host, "question", "model", "high"))["content"] == "done"
    options = host.sent[2]["params"]
    assert options["isolatedDynamicTools"] and options["ephemeral"]
    assert options["environments"] == options["dynamicTools"] == options["selectedCapabilityRoots"] == []
    assert options["baseInstructions"] and options["developerInstructions"]
    assert host.sent[3]["params"]["effort"] == "high"


def test_old_codex_never_receives_prompt_and_tool_events_are_refused():
    old = Protocol(old=True)
    with pytest.raises(ValueError, match="unsupported"):
        asyncio.run(_codex(old, "question", None, None))
    assert [item["method"] for item in old.sent] == ["initialize"]
    with pytest.raises(ValueError, match="tool_call_refused"):
        asyncio.run(_codex(Protocol(tool=True), "question", None, None))
