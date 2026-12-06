// A-10/A-11: evaluates the real functions extracted from markdown-text.tsx (argv[2]).
import fs from "node:fs"
const src = fs.readFileSync(process.argv[2], "utf8")
const grab = (n) => { const m = src.match(new RegExp(`function ${n}\\([^)]*\\)[^{]*\\{[\\s\\S]*?\\n\\}`)); return m ? m[0].replace(/\((\w+): string\)(: [\w |]+)?\s*\{/, "($1) {") : "" }
const names = ["markdownFilePath","decodeMarkdownFilePath","stripLineSuffix","parseInlineFileRef","isMarkdownFilePath"]
const code = names.map(grab).join("\n")
const api = new Function(code + `;return {
  href: typeof markdownFilePath==='function' ? markdownFilePath : (h)=> isMarkdownFilePath(h) ? stripLineSuffix(decodeMarkdownFilePath(h)) : null,
  inline: parseInlineFileRef }`)()
const H = [
 ["english","src/app/main.ts"],["chinese","docs/%E8%AE%BE%E8%AE%A1.md"],["chinese-raw","docs/设计.md"],["space","my%20dir/a%20b.md"],
 ["literal %20 filename","a%2520b.md"],["literal %2F filename","a%252Fb.md"],["%2F in name","a%2Fb.md"],["double-encoded","%25E8%25AE%25BE.md"],
 ["invalid %","bad%ZZ.md"],["incomplete %E8","x%E8.md"],["query","a.md?raw=1"],["fragment","a.md#L10"],["query+fragment","a.md?x=1#y"],
 ["real ? in name (%3F)","what%3F.md"],["real # in name (%23)","issue%231.md"],["line suffix","a.md:12:3"],
 ["windows backslash","C:\\Users\\me\\%E6%96%87.md"],["windows slash","C:/Users/me/a.md"],["drive-relative C:foo","C:foo.md"],
 ["UNC \\\\server","\\\\server\\share\\a.md"],["UNC //server","//server/share/a.md"],["UNC encoded %5C%5C","%5C%5Cserver%5Cshare%5Ca.md"],
 ["linux abs","/home/u/%E4%B8%AD.md"],["traversal encoded","%2E%2E/%2E%2E/etc/passwd"],["traversal ..%2F","..%2F..%2Fetc%2Fpasswd"],["null %00","a%00.md"],
 ["http","https://x.com/a.md"],["mailto","mailto:a@b"],["anchor","#sec"],["javascript","javascript:alert(1)"],["JaVaScRiPt","JaVaScRiPt:alert(1)"],
 ["javascript encoded colon","javascript%3Aalert(1)"],["data","data:text/html,<script>alert(1)</script>"],["vbscript","vbscript:msgbox(1)"],
 ["file:///","file:///etc/passwd"],["file encoded","file%3A%2F%2F%2Fetc%2Fpasswd"],["custom scheme","vscode://file/a.md"],["blob","blob:https://x/1"],
]
const I = ["src/中文/设计.md","src/a%20b.md","a.md","dir/a.md:10","dir/a.md?x","javascript:alert(1)/a.md","C:\\dir\\a.md","\\\\srv\\share\\a.md","https://x.com/a.md"]
const safe = (v) => v === null ? null : JSON.stringify(v)
console.log(JSON.stringify({ file: process.argv[2], href: H.map(([k,h]) => ({ case:k, href:h, path: safe(api.href(h)) })),
  inline: I.map(t => ({ inline:t, path: safe(api.inline(t)) })) }, null, 1))
