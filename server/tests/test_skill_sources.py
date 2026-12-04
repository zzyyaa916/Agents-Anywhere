import pytest
from agent_server.core.skills import resolve_skill


@pytest.mark.parametrize(
    "text,source,skill",
    [
        (
            "Follow https://skillsmp.com/skill-install/prompt.md to install Agent Skills from https://github.com/mattpocock/skills.",
            "https://github.com/mattpocock/skills",
            None,
        ),
        (
            "Follow https://skillsmp.com/skill-install/prompt.md to install Agent Skills from https://github.com/cursor/plugins.",
            "https://github.com/cursor/plugins",
            None,
        ),
        ("npx skills add heydamir/unslop", "https://github.com/heydamir/unslop", None),
        (
            "npx skills add owner/repo --skill ponytail",
            "https://github.com/owner/repo",
            "ponytail",
        ),
        (
            "npx skills add https://github.com/owner/repo --skill ponytail",
            "https://github.com/owner/repo",
            "ponytail",
        ),
        ("owner/repo@ponytail", "https://github.com/owner/repo", "ponytail"),
        (
            "https://github.com/owner/repo/tree/main/skills/ponytail",
            "https://github.com/owner/repo",
            "ponytail",
        ),
    ],
)
def test_real_installation_formats(text, source, skill):
    result = resolve_skill(text)
    assert result["kind"] == "one" and result["originalText"] == text
    assert result["candidates"][0]["source"] == source
    assert result["candidates"][0]["skill"] == skill


@pytest.mark.parametrize(
    "text",
    [
        "install something useful",
        "npx skills add owner/repo && touch /tmp/victim",
        "npx skills add owner/repo --skill",
        "npx skills add owner/repo --unknown value",
        "npx skills add 'owner/repo",
        "https://github.com.evil.test/owner/repo",
        "https://github.com/owner/repo/tree/main/%2e%2e/escape",
        "owner/repo@one@two",
        "Follow https://skillsmp.com/prompt.md to install Agent Skills from ftp://github.com/owner/repo.",
        "npx skills add owner/repo --skill ../../escape",
        "npx skills add $(echo owner/repo)",
    ],
)
def test_unrecognized_keeps_original_without_guessing_or_executing(text):
    assert resolve_skill(text) == {
        "kind": "none",
        "candidates": [],
        "originalText": text,
    }


def test_empty_skills_preserve_legacy_queue_fingerprints():
    from agent_server.core.auto_resume import fingerprint

    old = [
        [
            "message-1",
            {"content": "work", "attachments": [], "clientMessageId": "message-1"},
        ]
    ]
    new = [["message-1", {**old[0][1], "skills": []}]]
    assert fingerprint(old) == fingerprint(new)
    assert fingerprint(old) != fingerprint(
        [["message-1", {**old[0][1], "skills": ["ponytail"]}]]
    )


def test_context_projection_uses_native_values_and_never_model_constants():
    from agent_server.core.models import SessionRuntimeState

    base = {
        "sessionId": "session",
        "runtime": "codex",
        "updatedSeq": 1,
        "createdAt": "2026-12-04T00:00:00Z",
        "updatedAt": "2026-12-04T00:00:00Z",
    }
    state = SessionRuntimeState(
        **base, metadata={"contextUsage": {"used": 23456, "size": 123456}}
    )
    assert state.contextUsed == 23456 and state.contextLimit == 123456
    unknown = SessionRuntimeState(**base, metadata={"model": "any-real-model"})
    assert unknown.contextUsed is None and unknown.contextLimit is None
    invalid = SessionRuntimeState(
        **base, metadata={"contextUsage": {"used": True, "size": 0}}
    )
    assert invalid.contextUsed is None and invalid.contextLimit is None


@pytest.mark.parametrize("text", ["ponytail", "技能", "code-review"])
def test_single_keyword_returns_search(text):
    assert resolve_skill(text) == {"kind": "search", "candidates": [], "originalText": text}
