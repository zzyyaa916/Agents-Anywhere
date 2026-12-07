"""A-12 Windows boundary (runs only on real Windows; part of the joint acceptance)."""
import os
import subprocess
import sys

import pytest

pytestmark = pytest.mark.skipif(sys.platform != "win32", reason="requires real Windows filesystem semantics")


@pytest.fixture
def tree(tmp_path):
    from connector.local.secure_fs import Grant

    root = tmp_path / "Project"
    (root / "src").mkdir(parents=True)
    (root / "src" / "a.txt").write_text("inside")
    (tmp_path / "outside").mkdir()
    (tmp_path / "outside" / "secret.txt").write_text("secret")
    (tmp_path / "Project-evil").mkdir()
    (tmp_path / "Project-evil" / "x.txt").write_text("evil")
    return tmp_path, [Grant(str(root))], str(root)


def read(grants, path, root):
    from connector.local import secure_fs

    with secure_fs.open_beneath(grants, path, default_root=root, want="file") as (fd, _):
        return os.read(fd, 1 << 16).decode()


def test_inside_and_case_insensitive(tree):
    _base, grants, root = tree
    assert read(grants, r"src\a.txt", root) == "inside"
    assert read(grants, root.upper() + r"\SRC\A.TXT", root) == "inside"
    assert read(grants, root.replace("\\", "/") + "/src/a.txt", root) == "inside"


@pytest.mark.parametrize("path", [r"..\outside\secret.txt", r"src\..\..\outside\secret.txt",
                                  "{base}\\outside\\secret.txt", "{base}\\Project-evil\\x.txt",
                                  "\\\\?\\{base}\\outside\\secret.txt", "src\\a.txt\x00x"])
def test_outside_refused(tree, path):
    from connector.local.secure_fs import AccessDenied

    base, grants, root = tree
    with pytest.raises(AccessDenied):
        read(grants, path.format(base=base), root)


def test_junction_escape_refused(tree):
    from connector.local.secure_fs import AccessDenied

    base, grants, root = tree
    subprocess.run(["cmd", "/c", "mklink", "/J", str(base / "Project" / "jdir"), str(base / "outside")],
                   check=True, capture_output=True)
    with pytest.raises(AccessDenied):
        read(grants, r"jdir\secret.txt", root)


def test_directory_symlink_escape_refused(tree):
    from connector.local.secure_fs import AccessDenied

    base, grants, root = tree
    try:
        os.symlink(base / "outside", base / "Project" / "ldir", target_is_directory=True)
    except OSError:
        pytest.skip("symlink privilege not granted to this account (junction test still covers reparse points)")
    with pytest.raises(AccessDenied):
        read(grants, r"ldir\secret.txt", root)


def test_root_replaced_by_junction_refused(tree):
    from connector.local.secure_fs import AccessDenied

    base, grants, root = tree
    os.rename(base / "Project", base / "Project-moved")
    subprocess.run(["cmd", "/c", "mklink", "/J", str(base / "Project"), str(base / "outside")],
                   check=True, capture_output=True)
    with pytest.raises(AccessDenied):
        read(grants, "secret.txt", root)


def test_write_cannot_escape(tree):
    from connector.local import secure_fs
    from connector.local.secure_fs import AccessDenied

    base, grants, root = tree
    with secure_fs.open_beneath(grants, r"src\new.txt", default_root=root, want="file",
                                write_flags=os.O_RDWR | os.O_CREAT | os.O_EXCL) as (fd, _):
        os.write(fd, b"ok")
    assert (base / "Project" / "src" / "new.txt").read_text() == "ok"
    with pytest.raises(AccessDenied), secure_fs.open_beneath(
            grants, r"..\outside\pwn.txt", default_root=root, want="file", write_flags=os.O_RDWR | os.O_CREAT):
        pass
    assert not (base / "outside" / "pwn.txt").exists()


def test_authorized_root_ancestor_junction_refused(tmp_path):
    # TA-04: C:\...\parent replaced by a junction while parent\Project stays a real directory.
    from connector.local import secure_fs
    from connector.local.secure_fs import AccessDenied, Grant

    (tmp_path / "outside" / "Project").mkdir(parents=True)
    (tmp_path / "outside" / "Project" / "secret.txt").write_text("secret")
    subprocess.run(["cmd", "/c", "mklink", "/J", str(tmp_path / "parent"), str(tmp_path / "outside")],
                   check=True, capture_output=True)
    root = str(tmp_path / "parent" / "Project")
    with pytest.raises(AccessDenied), secure_fs.open_beneath([Grant(root)], "secret.txt", default_root=root,
                                                              want="file"):
        pass
