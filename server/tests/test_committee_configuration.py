import asyncio
from copy import deepcopy
from types import SimpleNamespace

import pytest
from agent_server.core.committee import Create, Member, MemberPatch
from agent_server.services.committee import CommitteeService
from pydantic import ValidationError


class MemoryStore:
    def __init__(self):
        self.state = None
        self.claimed = False

    async def get_connector(self, identifier):
        return SimpleNamespace(userId="owner")

    async def create_committee(self, state):
        self.state = deepcopy(state)
        return deepcopy(self.state)

    async def get_committee(self, identifier, user_id):
        if user_id != "owner" or identifier != self.state["id"]:
            raise KeyError(identifier)
        return deepcopy(self.state)

    async def patch_committee_member(self, identifier, runtime_id, user_id, values, expected):
        await self.get_committee(identifier, user_id)
        member = next(m for m in self.state["members"] if m["runtimeId"] == runtime_id)
        if any(member.get(k) != expected.get(k) for k in ("model", "effort", "speakMode", "activity")):
            raise ValueError("configuration changed")
        member.update(values)
        return deepcopy(self.state)

    async def claim_committee(self, identifier, user_id=None):
        if (
            self.claimed
            or user_id not in (None, "owner")
            or identifier != self.state["id"]
        ):
            return None
        self.claimed = True
        return deepcopy(self.state)

    async def save_committee(self, state, release=True):
        current = {m["runtimeId"]: m for m in self.state["members"]}
        for member in state["members"]:
            member.update({k: current[member["runtimeId"]].get(k) for k in ("model", "effort", "speakMode", "activity")})
        self.state = deepcopy(state)
        self.claimed = not release


def setup():
    store = MemoryStore()
    calls = []

    async def request(connector, method, params, **kwargs):
        if method == "committee.members":
            return {
                "members": [
                    {"runtimeId": r, "runtime": r, "name": r, "available": True}
                    for r in ("a", "b", "c")
                ]
            }
        if method == "runtime.modelCatalog":
            return {
                "catalog": {
                    "models": [
                        {
                            "id": "real-model",
                            "default": True,
                            "reasoningItems": [
                                {"id": "high", "metadata": {"enabled": True}},
                                {"id": "disabled", "metadata": {"enabled": False}},
                            ],
                        },
                    ]
                }
            }
        assert method == "committee.turn"
        calls.append(params)
        return {"content": '{"content":"response", "mentions":["c"]}'}

    return CommitteeService(store, SimpleNamespace(request=request)), calls


def test_configuration_persists_and_applies_on_next_dispatch():
    async def run():
        svc, calls = setup()
        state = await svc.create(
            Create(
                connectorId="device",
                topic="Discuss",
                members=[
                    {"runtimeId": "a", "speakMode": "active"},
                    {"runtimeId": "b", "speakMode": "mention_only"},
                ],
            ),
            "owner",
        )
        result = await svc.configure_member(
            state["id"],
            "a",
            MemberPatch(
                model="real-model",
                effort="high",
                speakMode="active",
            ),
            "owner",
        )
        assert result["members"][0]["model"] == "real-model"
        await svc.step(state["id"])
        assert calls[0]["model"] == "real-model" and calls[0]["effort"] == "high"
        assert svc.store.state["members"][0]["effort"] == "high"
        await svc.configure_member(
            state["id"], "a", MemberPatch(speakMode="silent"), "owner"
        )
        for _ in range(4):
            await svc.step(state["id"])
        assert len(calls) == 1
        assert svc.store.state["status"] == "finished"

    asyncio.run(run())


def test_explicit_mentions_never_wake_silent_or_unmentioned_members():
    async def run():
        svc, calls = setup()
        state = await svc.create(
            Create(
                connectorId="device",
                topic="@a @b discuss",
                members=[
                    {"runtimeId": "a", "speakMode": "active"},
                    {"runtimeId": "b", "speakMode": "silent"},
                    {"runtimeId": "c", "speakMode": "active"},
                ],
            ),
            "owner",
        )
        for _ in range(6):
            await svc.step(state["id"])
        assert [c["runtimeId"] for c in calls] == ["a"]

    asyncio.run(run())


def test_creation_without_mentions_only_dispatches_active():
    async def run():
        svc, calls = setup()
        state = await svc.create(
            Create(
                connectorId="device",
                topic="Discuss",
                members=[
                    {"runtimeId": "a", "speakMode": "mention_only"},
                    {"runtimeId": "b", "speakMode": "silent"},
                ],
            ),
            "owner",
        )
        await svc.step(state["id"])
        assert calls == [] and svc.store.state["status"] == "finished"

    asyncio.run(run())


@pytest.mark.parametrize("values", [{"model": "invented"}, {"effort": "disabled"}])
def test_invalid_selection_does_not_mutate_state(values):
    async def run():
        svc, _ = setup()
        state = await svc.create(
            Create(
                connectorId="device",
                topic="Discuss",
                members=[
                    {"runtimeId": "a"},
                    {"runtimeId": "b"},
                ],
            ),
            "owner",
        )
        before = deepcopy(svc.store.state)
        with pytest.raises(ValueError):
            await svc.configure_member(state["id"], "a", MemberPatch(**values), "owner")
        assert svc.store.state == before
        assert not svc.store.claimed
        with pytest.raises(KeyError):
            await svc.configure_member(
                state["id"], "a", MemberPatch(speakMode="silent"), "other"
            )
        assert svc.store.state == before
        svc.store.claimed = True
        await svc.configure_member(state["id"], "a", MemberPatch(speakMode="silent"), "owner")
        assert svc.store.state["members"][0]["speakMode"] == "silent"
        assert svc.store.claimed

    asyncio.run(run())


def test_legacy_activity_and_conflicting_modes():
    assert Member(runtimeId="a").speakMode == "mention_only"
    assert Member(runtimeId="a", speakMode="active").activity == "active"
    with pytest.raises(ValidationError):
        Member(runtimeId="a", speakMode="active", activity="silent")
    for values in ({}, {"speakMode": None}):
        with pytest.raises(ValidationError):
            MemberPatch(**values)


def test_member_patch_http_contract():
    from agent_server.api import committee
    from fastapi import FastAPI
    from fastapi.testclient import TestClient

    svc, _ = setup()
    state = asyncio.run(
        svc.create(
            Create(
                connectorId="device",
                topic="Discuss",
                members=[{"runtimeId": "a"}, {"runtimeId": "b"}],
            ),
            "owner",
        )
    )
    app = FastAPI()
    app.include_router(committee.router, prefix="/api/v2")
    app.dependency_overrides[committee.service] = lambda: svc
    app.dependency_overrides[committee.current_user_id] = lambda: "owner"
    path = f"/api/v2/committees/{state['id']}/members/a"
    with TestClient(app) as client:
        result = client.patch(
            path, json={"speakMode": "active", "model": "real-model", "effort": "high"}
        )
        assert result.status_code == 200
        assert result.json()["members"][0]["activity"] == "active"
        assert client.patch(path, json={"model": "made-up"}).status_code == 409
        assert client.patch(path, json={"speakMode": None}).status_code == 422
        assert client.patch(path, json={"unknown": True}).status_code == 422
        assert (
            client.patch(
                path[:-1] + "missing", json={"speakMode": "silent"}
            ).status_code
            == 404
        )
        app.dependency_overrides[committee.current_user_id] = lambda: "other"
        assert client.patch(path, json={"speakMode": "silent"}).status_code == 404


def test_migration_preserves_members_and_authorized_targets(monkeypatch):
    import importlib.util
    import json
    from pathlib import Path

    import sqlalchemy as sa

    path = Path(__file__).parents[1] / "migrations/versions/v2_67.py"
    spec = importlib.util.spec_from_file_location("committee_migration", path)
    migration = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(migration)
    state = {
        "members": [{"runtimeId": "a", "activity": "mentioned"}],
        "messages": [{"sender": "user", "content": "@a reply", "mentions": ["a"]}],
        "explicitGroup": True,
    }
    engine = sa.create_engine("sqlite://")
    with engine.begin() as conn:
        conn.execute(
            sa.text("CREATE TABLE committees (id TEXT PRIMARY KEY, payload TEXT)")
        )
        conn.execute(
            sa.text("INSERT INTO committees VALUES ('group', :payload)"),
            {"payload": json.dumps(state)},
        )
        monkeypatch.setattr(migration.op, "get_bind", lambda: conn)
        migration.upgrade()
        updated = json.loads(
            conn.execute(sa.text("SELECT payload FROM committees")).scalar_one()
        )
        assert updated["members"][0] == {
            "runtimeId": "a",
            "activity": "mentioned",
            "speakMode": "mention_only",
            "model": None,
            "effort": None,
        }
        assert updated["explicitTargets"] == ["a"]
        assert updated["messages"] == state["messages"]
        migration.upgrade()
        assert (
            json.loads(
                conn.execute(sa.text("SELECT payload FROM committees")).scalar_one()
            )
            == updated
        )
        migration.downgrade()
        assert (
            json.loads(
                conn.execute(sa.text("SELECT payload FROM committees")).scalar_one()
            )
            == updated
        )


@pytest.mark.parametrize(
    ("mode", "text", "answers"),
    [
        ("silent", "@a hi", False),
        ("silent", "@b hi", False),
        ("silent", "hi", False),
        ("mention_only", "@a hi", True),
        ("mention_only", "@b hi", False),
        ("mention_only", "hi", False),
        ("active", "@a hi", True),
        ("active", "@b hi", False),
        ("active", "hi", True),
    ],
)
def test_speaking_rule_matrix_covers_all_nine_cells(mode, text, answers):
    """The 9-cell table in the construction order, checked on the shared rule."""
    from agent_server.core.committee import eligible_members, mentions

    members = [
        {"runtimeId": "a", "name": "a", "speakMode": mode},
        {"runtimeId": "b", "name": "b", "speakMode": "active"},
        {"runtimeId": "c", "name": "c", "speakMode": "active"},
    ]
    explicit = mentions(text, members)
    selected = eligible_members(members, explicit)
    assert ("a" in selected) is answers
    # Other active members join only when nobody was addressed.
    assert ("b" in selected) is (explicit == [] or "b" in explicit)
    assert ("c" in selected) is (explicit == [])


def test_creation_first_message_respects_the_same_matrix():
    async def run():
        svc, calls = setup()
        state = await svc.create(
            Create(
                connectorId="device",
                topic="@b first message",
                members=[
                    {"runtimeId": "a", "speakMode": "silent"},
                    {"runtimeId": "b", "speakMode": "mention_only"},
                    {"runtimeId": "c", "speakMode": "active"},
                ],
            ),
            "owner",
        )
        await svc.step(state["id"])
        assert [c["runtimeId"] for c in calls] == ["b"]

    asyncio.run(run())
