import assert from "node:assert/strict"
import test from "node:test"
import { registerSource } from "./helpers/onboarding-source.mjs"
registerSource()
const {clientInfo, latestRelease} = await import("../src/components/settings/about-updates.tsx")
const release = (version, platform="win32") => {
  const tag_name = "v"+version+"-fork"
  const name = platform==="win32" ? "Agents.Anywhere.Fork.Setup."+version+".exe" : "Agents.Anywhere.Fork-"+version+"-x64.pkg"
  return {tag_name,assets:[{name,size:42,digest:"sha256:"+"1".repeat(64),
    browser_download_url:"https://github.com/zzyyaa916/Agents-Anywhere/releases/download/"+tag_name+"/"+name}]}
}
test("desktop reports the installed version independently from the deployed web build",()=>{
  assert.deepEqual(clientInfo("Electron/39 AAFork/2.9.8/win32","2.10.1"),{platform:"win32",version:"2.9.8",native:true})
  assert.equal(clientInfo("Chrome","2.10.1").version,"2.10.1")
  assert.equal(clientInfo("Electron/39 AAFork/2.9.8/darwin","2.9.7").platform,"darwin")
})
test("scan stable releases numerically and require matching installer with valid checksum",()=>{
  const rows=[release("2.10.1","darwin"),release("2.10.0"),release("2.9.9"),{...release("3.0.0"),draft:true},{...release("4.0.0"),prerelease:true}]
  assert.equal(latestRelease(rows,"win32"),"2.10.0")
  assert.equal(latestRelease(rows,"darwin"),"2.10.1")
  assert.equal(latestRelease(rows,"web"),"2.10.1")
  rows[1].assets[0].digest=""
  assert.equal(latestRelease(rows,"win32"),"2.9.9")
})
