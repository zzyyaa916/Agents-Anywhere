import pytest

from agent_server.core.file_access import FileAccessDenied, authorize, is_broad_root, normalise_root

ROOTS = ["/work/project", "/data/granted"]


@pytest.mark.parametrize("path,expected", [
    ("src/a.ts", "/work/project/src/a.ts"),
    ("/work/project/src/a.ts", "/work/project/src/a.ts"),
    ("/data/granted/b.txt", "/data/granted/b.txt"),
    ("./src//a.ts", "/work/project/src/a.ts"),
    ("100%25 done.md", "/work/project/100%25 done.md"),  # literal percent, not decoded again
])
def test_allowed(path, expected):
    assert authorize(ROOTS, path, default_root="/work/project").path == expected


@pytest.mark.parametrize("path", [
    "../outside/secret",
    "src/../../outside",
    "/work/project/../outside/x",
    "/work/project-evil/x",
    "/work/projectx",
    "/etc/passwd",
    "/",
    "a\x00b",
])
def test_denied(path):
    with pytest.raises(FileAccessDenied):
        authorize(ROOTS, path, default_root="/work/project")


def test_relative_path_needs_authorized_workdir():
    with pytest.raises(FileAccessDenied):
        authorize(["/data/granted"], "src/a.ts", default_root=None)


def test_no_grants_denies_everything():
    with pytest.raises(FileAccessDenied):
        authorize([], "/work/project/a", default_root="/work/project")


def test_windows_case_and_separators():
    roots = [r"C:\Users\me\proj"]
    assert authorize(roots, r"c:/users/ME/proj/a.txt", default_root=roots[0], windows=True).root == roots[0]
    for bad in (r"C:\Users\me\proj-evil\a", r"C:\Users\me\proj\..\x", r"D:\Users\me\proj\a"):
        with pytest.raises(FileAccessDenied):
            authorize(roots, bad, default_root=roots[0], windows=True)


def test_root_normalisation_and_broad_roots():
    assert normalise_root("/work/project/", windows=False) == "/work/project"
    for bad in ("relative/dir", "/a/../b", "", "/a\x00"):
        with pytest.raises(FileAccessDenied):
            normalise_root(bad, windows=False)
    with pytest.raises(FileAccessDenied):
        normalise_root("\\\\?\\C:\\x", windows=True)
    assert is_broad_root("/", windows=False)
    assert is_broad_root("/home", windows=False)
    assert is_broad_root("/home/me", windows=False, home="/home/me")
    assert not is_broad_root("/home/me/proj", windows=False, home="/home/me")
    assert not is_broad_root("/srv/data/x", windows=False)
    assert is_broad_root("C:\\", windows=True)
    assert is_broad_root("/home/alice", windows=False)
    assert is_broad_root("/Users/alice", windows=False)
    assert is_broad_root("C:\\Users\\alice", windows=True)
    assert not is_broad_root("/home/alice/work", windows=False)
