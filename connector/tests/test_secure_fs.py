import os
import sys

import pytest
from connector.local import secure_fs as sf
from connector.local.secure_fs import AccessDenied, Grant

# Linux openat implementation suite; Windows is covered by test_secure_fs_windows.py.
pytestmark = pytest.mark.skipif(not sys.platform.startswith("linux"), reason="Linux openat implementation suite")


@pytest.fixture
def tree(tmp_path):
    root = tmp_path / "project"
    (root / "src").mkdir(parents=True)
    (root / "src" / "a.txt").write_text("inside")
    outside = tmp_path / "outside"
    outside.mkdir()
    (outside / "secret.txt").write_text("secret")
    evil = tmp_path / "project-evil"
    evil.mkdir()
    (evil / "x.txt").write_text("evil")
    extra = tmp_path / "granted"
    extra.mkdir()
    (extra / "b.txt").write_text("granted")
    return tmp_path, [Grant(str(root)), Grant(str(extra))], str(root)


def read(grants, path, root):
    with sf.open_beneath(grants, path, default_root=root, want="file") as (fd, _):
        return sf.read_all(fd, 1 << 20).decode()


def test_inside_and_explicit_grant_allowed(tree):
    base, grants, root = tree
    assert read(grants, "src/a.txt", root) == "inside"
    assert read(grants, f"{root}/src/a.txt", root) == "inside"
    assert read(grants, str(base / "granted" / "b.txt"), root) == "granted"


@pytest.mark.parametrize("path", [
    "../outside/secret.txt",
    "src/../../outside/secret.txt",
    "{base}/outside/secret.txt",
    "{base}/project-evil/x.txt",
    "{base}/project/../outside/secret.txt",
    "src/a.txt\x00.png",
])
def test_outside_rejected(tree, path):
    base, grants, root = tree
    with pytest.raises(AccessDenied):
        read(grants, path.format(base=base), root)


def test_symlink_escape_rejected(tree):
    base, grants, root = tree
    os.symlink(base / "outside" / "secret.txt", base / "project" / "link.txt")
    os.symlink(base / "outside", base / "project" / "linkdir")
    with pytest.raises(AccessDenied):
        read(grants, "link.txt", root)
    with pytest.raises((AccessDenied, NotADirectoryError)):
        read(grants, "linkdir/secret.txt", root)


def test_root_replaced_by_symlink_rejected(tree):
    base, grants, root = tree
    os.rename(base / "project", base / "project-moved")
    os.symlink(base / "outside", base / "project")
    with pytest.raises(AccessDenied):
        read(grants, "secret.txt", root)


def test_write_beneath_root_only(tree):
    base, grants, root = tree
    flags = os.O_WRONLY | os.O_CREAT | os.O_TRUNC
    with sf.open_beneath(grants, "src/new.txt", default_root=root, want="file", write_flags=flags) as (fd, _):
        os.write(fd, b"ok")
    assert (base / "project" / "src" / "new.txt").read_text() == "ok"
    with pytest.raises(AccessDenied), sf.open_beneath(grants, "../outside/w.txt", default_root=root, want="file", write_flags=flags):
        pass
    assert not (base / "outside" / "w.txt").exists()
    os.symlink(base / "outside" / "secret.txt", base / "project" / "wlink")
    with pytest.raises(AccessDenied), sf.open_beneath(grants, "wlink", default_root=root, want="file", write_flags=flags):
        pass
    assert (base / "outside" / "secret.txt").read_text() == "secret"


def test_directory_listing_bounded(tree):
    base, grants, root = tree
    with sf.open_beneath(grants, "", default_root=root, want="dir") as (fd, display):
        assert sorted(os.listdir(fd)) == ["src"] and display == root
    with pytest.raises(AccessDenied), sf.open_beneath(grants, str(base), default_root=root, want="dir"):
        pass


def test_no_grants_rejects(tree):
    _base, _grants, root = tree
    with pytest.raises(AccessDenied):
        read([], "src/a.txt", root)
