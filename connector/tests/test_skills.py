import asyncio
import io
import stat
import zipfile
from types import SimpleNamespace

import httpx
import pytest
from connector.local import skills


def archive(entries):
    data = io.BytesIO()
    with zipfile.ZipFile(data, "w") as output:
        for name, content in entries.items():
            output.writestr(name, content)
    return data.getvalue()


@pytest.fixture
def device(tmp_path, monkeypatch):
    monkeypatch.setattr(skills, "connector_data_dir", lambda: tmp_path)
    return SimpleNamespace(skill_directories=list)


def test_multiple_skills_require_selection_and_install_never_executes(device, tmp_path):
    data = archive(
        {
            "repo-main/a/SKILL.md": "---\nname: a\ndescription: Python testing\n---\nDo useful work",
            "repo-main/b/SKILL.md": "---\nname: b\n---\nOther skill",
            "repo-main/a/install.sh": "touch /should-never-be-executed",
        }
    )
    choice = skills.install_archive(data, device, "https://github.com/owner/repo")
    assert choice["status"] == "selection_required"
    assert [s["name"] for s in choice["candidates"]] == ["a", "b"]
    assert skills.listing(device)["skills"] == []
    result = skills.install_archive(
        data, device, "https://github.com/owner/repo", skill="a"
    )
    assert result["status"] == "installed"
    listing = skills.listing(device)["skills"]
    assert len(listing) == 1 and listing[0]["name"] == "a"
    assert (tmp_path / "skills/a/install.sh").stat().st_mode & 0o111 == 0
    with pytest.raises(ValueError, match="already_installed"):
        skills.install_archive(data, device, "https://github.com/owner/repo", skill="a")
    content = skills.message_content(device, "original user content", ["a"])
    assert "Python testing" in content and content.endswith("original user content")
    assert skills.message_content(device, "original", []) == "original"
    with pytest.raises(ValueError, match="not_installed"):
        skills.message_content(device, "original", ["missing"])
    assert skills.delete_skill(device, "a") == {"ok": True, "scope": "device"}
    assert skills.listing(device)["skills"] == []


@pytest.mark.parametrize(
    "name",
    [
        "../escape",
        "/absolute",
        "repo/../../escape",
        "C:/Windows/escape",
        "repo\\escape",
    ],
)
def test_archive_paths_cannot_escape(device, tmp_path, name):
    data = archive({"repo/a/SKILL.md": "skill", name: "bad"})
    with pytest.raises(ValueError, match="unsafe_skill_archive"):
        skills.install_archive(data, device, "https://github.com/owner/repo")
    assert skills.listing(device)["skills"] == []


def test_archive_links_are_refused(device):
    data = io.BytesIO()
    with zipfile.ZipFile(data, "w") as output:
        info = zipfile.ZipInfo("repo/a/SKILL.md")
        info.create_system = 3
        info.external_attr = (stat.S_IFLNK | 0o777) << 16
        output.writestr(info, "/etc/passwd")
    with pytest.raises(ValueError, match="unsafe_skill_archive"):
        skills.install_archive(data.getvalue(), device, "https://github.com/owner/repo")


def test_real_folded_skill_description_is_preserved():
    name, description = skills.metadata(
        "---\nname: ponytail\ndescription: >\n  Use the smallest complete change.\n  Keep verification meaningful.\n---\nInstructions",
        "fallback",
    )
    assert name == "ponytail"
    assert (
        description == "Use the smallest complete change. Keep verification meaningful."
    )


def test_download_uses_only_github_and_pinned_commit(device):
    sha = "a" * 40
    requested = []
    data = archive({"repo-main/SKILL.md": "---\nname: real-skill\n---\nDo work"})

    def response(request):
        requested.append(str(request.url))
        if request.url.host == "api.github.com":
            return httpx.Response(200, json={"sha": sha})
        assert str(request.url) == f"https://codeload.github.com/owner/repo/zip/{sha}"
        return httpx.Response(200, content=data)

    result = asyncio.run(
        skills.install(
            device,
            "https://github.com/owner/repo",
            transport=httpx.MockTransport(response),
        )
    )
    assert result["status"] == "installed" and len(requested) == 2
    with pytest.raises(ValueError, match="invalid_skill_source"):
        asyncio.run(
            skills.install(
                device,
                "https://localhost/repo",
                transport=httpx.MockTransport(response),
            )
        )


def test_local_recommendations_have_evidence_and_exclude_installed(device, tmp_path):
    data = archive(
        {
            "repo/a/SKILL.md": "---\nname: python-testing\ndescription: pytest python tests\n---\nTest well",
            "repo/b/SKILL.md": "---\nname: other\ndescription: unrelated\n---\nOther",
        }
    )
    skills.install_archive(data, device, "https://github.com/owner/repo")
    project = tmp_path / "project"
    project.mkdir()
    (project / "pyproject.toml").write_text(
        '[project]\nname="python-testing"\n[dependency-groups]\ndev=["pytest"]'
    )
    params = {"root": str(project)}
    recommendations = skills.recommendations(device, params)["recommendations"]
    assert recommendations[0]["name"] == "python-testing"
    assert "pyproject.toml" in recommendations[0]["reason"]
    assert "pytest" in recommendations[0]["reason"]
    skills.install_archive(
        data, device, "https://github.com/owner/repo", skill="python-testing"
    )
    assert skills.recommendations(device, params)["recommendations"] == []
