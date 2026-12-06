// Extracts the real functions from markdown-text.tsx (current or old) and evaluates edge cases.
import fs from "node:fs"
const src = fs.readFileSync(process.argv[2], "utf8")
const grab = (name) => { const m = src.match(new RegExp(`function ${name}\\([^)]*\\)[^{]*\\{[\\s\\S]*?\\n\\}`)); return m ? m[0].replace(/\((\w+): string\)(: \w+(\s*\|\s*null)?)?/, "($1)") : null }
const names = ["decodeMarkdownFilePath","stripLineSuffix","parseInlineFileRef","isMarkdownFilePath"]
const code = names.map(grab).filter(Boolean).join("\n")
const f = new Function(code + `; return { decode: typeof decodeMarkdownFilePath==='function'?decodeMarkdownFilePath:(h)=>h, stripLineSuffix, parseInlineFileRef, isMarkdownFilePath }`)()
const href = (h) => f.isMarkdownFilePath(h) ? f.stripLineSuffix(f.decode(h)) : null
const cases = [
 ["english", "src/app/main.ts"], ["chinese-name", "docs/%E8%AE%BE%E8%AE%A1.md"], ["chinese-dir", "%E6%96%87%E6%A1%A3/readme.md"],
 ["space", "my%20dir/a%20b.md"], ["literal-%20-name(encoded as %2520)", "a%2520b.md"], ["literal-%20 unencoded", "a%20b.md"],
 ["literal-%2F-name(encoded %252F)", "a%252Fb.md"], ["%2F slash injection", "a%2Fb.md"], ["double-encoded chinese", "%25E8%25AE%25BE.md"],
 ["invalid %", "bad%ZZ.md"], ["incomplete %E8", "x%E8.md"], ["query", "a.md?raw=1"], ["fragment", "a.md#L10"], ["line suffix", "a.md:12:3"],
 ["windows abs", "C:\\Users\\me\\%E6%96%87.md"], ["windows fwd", "C:/Users/me/a.md"], ["linux abs", "/home/u/%E4%B8%AD.md"],
 ["traversal encoded", "%2E%2E/%2E%2E/etc/passwd"], ["traversal encoded slash", "..%2F..%2Fetc%2Fpasswd"], ["null byte", "a%00.md"],
 ["http", "https://x.com/a.md"], ["mailto", "mailto:a@b"], ["anchor", "#sec"], ["protocol-relative", "//host/a"], ["javascript:", "javascript:alert(1)"], ["file:", "file:///etc/passwd"],
]
const out = cases.map(([k, h]) => ({ case: k, href: h, path: href(h) }))
const inline = ["src/中文/设计.md", "src/a%20b.md", "a.md", "dir/a.md:10"].map(t => ({ inline: t, path: f.parseInlineFileRef(t) }))
console.log(JSON.stringify({ file: process.argv[2], hasDecode: !!grab("decodeMarkdownFilePath"), out, inline }, null, 1))
