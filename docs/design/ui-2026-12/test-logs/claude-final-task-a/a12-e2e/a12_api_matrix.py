"""A-12 real Server -> real Connector file RPC matrix (no fakes on either side)."""
import json
import sys
import urllib.error
import urllib.parse
import urllib.request

P = "/tmp/aa-claude-final/e2e"
S = "http://127.0.0.1:56511/api/v2"
AT = open(P + "/.at").read().strip()
SID = open(P + "/.sid").read().strip()
CID = open(P + "/.cid").read().strip()
B = P + "/ws"
W = B + "/project/a12-e2e"
results = []


def call(method, path, body=None, query=None, token=AT):
    url = S + path + ("?" + urllib.parse.urlencode(query) if query else "")
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(url, data=data, method=method,
                                 headers={"content-type": "application/json",
                                          **({"authorization": "Bearer " + token} if token else {})})
    try:
        with urllib.request.urlopen(req, timeout=30) as response:
            return response.status, response.read().decode(errors="replace")
    except urllib.error.HTTPError as error:
        return error.code, error.read().decode(errors="replace")


def check(name, status, text, expect, forbid=None):
    ok = status == expect and (forbid is None or forbid not in text)
    results.append({"check": name, "status": status, "expected": expect, "pass": ok})
    print(("PASS " if ok else "FAIL ") + f"{name} -> {status} (expected {expect})", flush=True)


def read(path, **q):
    return call("POST", f"/connectors/{CID}/fs/readText", {"path": path, "maxBytes": 4096}, {"sessionId": SID, **q})


# Make sure exactly the working directory is granted.
grants = json.loads(call("GET", f"/sessions/{SID}/file-grants")[1])["grants"]
for g in grants:
    if g["kind"] != "workdir":
        call("DELETE", f"/sessions/{SID}/file-grants/{g['id']}")

s, t = read("src/a.txt"); check("relative path inside workdir", s, t, 200)
s, t = read(W + "/src/a.txt"); check("absolute path inside workdir", s, t, 200)
s, t = read("中文 目录/说明 100%.md"); check("Chinese, space and literal percent filename", s, t, 200)
s, t = read("中文%20目录/说明%20100%25.md"); check("encoded path is not decoded again (no such file)", s, t, 502, "标题")
s, t = read("../outside/secret.txt"); check("parent traversal", s, t, 403, "secret")
s, t = read("src/../../outside/secret.txt"); check("nested traversal", s, t, 403, "secret")
s, t = read(B + "/outside/secret.txt"); check("absolute sibling directory", s, t, 403, "secret")
s, t = read(W + "-evil/x.txt"); check("forged directory prefix", s, t, 403, "evil")
s, t = read("link.txt"); check("symlink file escape (Connector refusal)", s, t, 403, "secret")
s, t = read("linkdir/secret.txt"); check("symlink directory escape (Connector refusal)", s, t, 403, "secret")
s, t = read("src/a.txt\u0000x"); check("NUL byte", s, t, 403)
s, t = call("POST", f"/connectors/{CID}/fs/readText", {"path": "secret.txt", "maxBytes": 99},
            {"root": B + "/outside"}); check("client root without session", s, t, 403, "secret")
s, t = read("secret.txt", root=B + "/outside"); check("client root is ignored with session", s, t, 502, B + "/outside")
s, t = call("POST", f"/connectors/{CID}/fs/write", {"path": "../outside/pwn.txt", "content": "x"},
            {"sessionId": SID}); check("write outside", s, t, 403)
s, t = call("POST", f"/connectors/{CID}/fs/write", {"path": "link.txt", "content": "x"},
            {"sessionId": SID}); check("write through symlink", s, t, 403)
s, t = call("POST", f"/connectors/{CID}/fs/write", {"path": "src/new.txt", "content": "ok"},
            {"sessionId": SID}); check("write inside", s, t, 200)
s, t = call("POST", f"/connectors/{CID}/fs/list", {"path": B}, {"sessionId": SID}); check("list outside", s, t, 403)
s, t = call("POST", f"/connectors/{CID}/fs/list", {"path": "src"}, {"sessionId": SID}); check("list inside", s, t, 200)
s, t = call("POST", f"/connectors/{CID}/fs/list", {"root": B, "path": "."})
picker = json.loads(t)["result"]["entries"] if s == 200 else []
ok = s == 200 and picker and all(e["type"] == "directory" for e in picker) and not any(
    e["name"].endswith(".txt") for e in picker)
results.append({"check": "picker returns directory names only", "pass": bool(ok)})
print(("PASS " if ok else "FAIL ") + f"picker returns directory names only -> {[e['name'] for e in picker]}")
s, t = call("POST", f"/connectors/{CID}/fs/read", {"path": "../outside/secret.txt"}, {"sessionId": SID})
check("download outside", s, t, 403)
s, t = call("POST", f"/connectors/{CID}/fs/preview-token", {"path": "../outside/secret.txt"}, {"sessionId": SID})
check("preview token outside", s, t, 403)

# Download inside through the real transfer relay.
s, t = call("POST", f"/connectors/{CID}/fs/read", {"path": "src/a.txt"}, {"sessionId": SID})
check("download prepare inside", s, t, 200)
if s == 200:
    url = json.loads(t)["result"]["downloadUrl"]
    req = urllib.request.Request("http://127.0.0.1:56511" + url, headers={"authorization": "Bearer " + AT})
    try:
        body = urllib.request.urlopen(req, timeout=30).read()
        ok = body == b"inside\n"
    except urllib.error.HTTPError as error:
        ok, body = False, error.read()
    results.append({"check": "download transfer bytes inside", "pass": ok})
    print(("PASS " if ok else "FAIL ") + "download transfer bytes inside")

# Extra grant -> preview token -> revoke -> token and new access refused.
s, t = call("POST", f"/sessions/{SID}/file-grants", {"kind": "extra", "root": B + "/extra"})
gid = json.loads(t)["grant"]["id"] if s == 200 else None
check("grant extra", s, t, 200)
s, t = read(B + "/extra/b.txt"); check("read extra after grant", s, t, 200)
s, t = call("POST", f"/connectors/{CID}/fs/preview-token", {"path": B + "/extra/b.txt"}, {"sessionId": SID})
token = json.loads(t)["previewToken"] if s == 200 else ""
s, t = call("POST", "/connectors/fs/preview-session", {"previewToken": token}, token=None)
access = json.loads(t).get("previewAccessToken", "") if s == 200 else ""
check("preview session", s, t, 200)
s, t = call("POST", f"/connectors/{CID}/fs/read", {"path": B + "/extra/b.txt"}, {"sessionId": SID})
pending_url = json.loads(t)["result"]["downloadUrl"] if s == 200 else ""
call("DELETE", f"/sessions/{SID}/file-grants/{gid}")
s, t = read(B + "/extra/b.txt"); check("read extra after revoke", s, t, 403, "extra")
s, t = call("POST", "/connectors/fs/preview/readText", {"previewAccessToken": access, "maxBytes": 99}, token=None)
check("outstanding preview token after revoke", s, t, 403, "extra")
if pending_url:
    req = urllib.request.Request("http://127.0.0.1:56511" + pending_url, headers={"authorization": "Bearer " + AT})
    try:
        urllib.request.urlopen(req, timeout=30).read()
        code = 200
    except urllib.error.HTTPError as error:
        code = error.code
    check("transfer prepared before revoke cannot start after revoke", code, "", 403)

json.dump(results, open(P + "/a12-api-matrix-result.json", "w"), indent=2, ensure_ascii=False)
sys.exit(0 if all(r["pass"] for r in results) else 1)
