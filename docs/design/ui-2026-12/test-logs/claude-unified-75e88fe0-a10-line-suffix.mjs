import fs from "node:fs"
const src = fs.readFileSync(process.argv[2], "utf8")
const grab = (n) => { const m = src.match(new RegExp(`function ${n}\\([^)]*\\)[^{]*\\{[\\s\\S]*?\\n\\}`)); return m ? m[0].replace(/\((\w+): string\)(: [\w |]+)?\s*\{/, "($1) {") : "" }
const f = new Function(["markdownFilePath","stripLineSuffix","isMarkdownFilePath"].map(grab).join("\n")+";return markdownFilePath")()
for (const h of ["a.md:12","a.md:12:3","main.ts:10","dir/a.md:10","./a.md:12","README.md","c.md","x:y/a.md","C:/a.md:3"]) console.log(JSON.stringify([h, f(h)]))
