import assert from 'node:assert/strict'
import test from 'node:test'
import {readFileSync} from 'node:fs'
import {registerHooks} from 'node:module'
import {JSDOM} from 'jsdom'
import {registerSource} from './helpers/onboarding-source.mjs'
const dom=new JSDOM('<!doctype html><body></body>',{url:'https://test.invalid/',pretendToBeVisual:true})
for(const key of ['window','document','navigator','HTMLElement','Element','Node','Event','MutationObserver','getComputedStyle','CustomEvent']) Object.defineProperty(globalThis,key,{configurable:true,value:dom.window[key]})
globalThis.IS_REACT_ACT_ENVIRONMENT=true
globalThis.ResizeObserver = class { observe() {} unobserve() {} disconnect() {} }
globalThis.requestAnimationFrame = window.requestAnimationFrame.bind(window)
globalThis.cancelAnimationFrame = window.cancelAnimationFrame.bind(window)
const {createElement:h,act}=await import('react')
const {createRoot}=await import('react-dom/client')
const {NextIntlClientProvider}=await import('next-intl')
const source=registerSource()
const hook=registerHooks({load(url,context,next){
 if(url.endsWith('/components/workspace-context.tsx')) return {format:'module',shortCircuit:true,source:'export const useWorkspace=()=>globalThis.defaultAiWorkspace'}
 if(url.endsWith('/components/auth/auth-context.tsx')) return {format:'module',shortCircuit:true,source:'export const useAuth=()=>({session:{accessToken:"test"}})'}
 if(url.endsWith('/lib/api/index.ts')) return {format:'module',shortCircuit:true,source:'export const apiClient={get:()=>globalThis.defaultAiRead()}; export const apiPath=path=>path; export class ApiError extends Error {}'}
 return next(url,context)
}})
const {NewSessionPage}=await import('../src/components/pages/new-session-page.tsx')
const {dashboardApi}=await import('../src/features/dashboard/api.ts')
const {projectGitApi}=await import('../src/features/dashboard/project-git.ts')
const {directoryHint,projectHint}=await import('../src/features/new-session/workspace-git.ts')
const {committeesApi}=await import('../src/features/team/api.ts')
const {TeamMemberDrawerContent}=await import('../src/components/team/team-member-drawer.tsx')
hook.deregister();source.deregister()
const messages=JSON.parse(readFileSync(new URL('../messages/zh-CN.json',import.meta.url),'utf8'))
async function mount(t,fromTeam=false,options={}){
 let resolve
 globalThis.defaultAiRead=()=>new Promise(done=>{resolve=done})
 const connectors=options.connectors ?? [{id:'device',status:'online'}]
 const runtimes=connectors.flatMap(({id})=>['codex','claude'].map(runtimeType=>({connectorId:id,runtimeId:runtimeType,runtimeType,present:true,displayName:runtimeType})))
 globalThis.defaultAiWorkspace={connectors,projects:options.projects ?? [],runtimes}
 t.mock.method(dashboardApi,'getConnectorRuntimes',async(_,id)=>({runtimes:runtimes.filter(row=>row.connectorId===id)}))
 t.mock.method(dashboardApi,'getConnectorRuntimeModelCatalog',options.catalog ?? (async()=>({catalog:{models:[]}})))
 const host=document.createElement('div');document.body.append(host);const root=createRoot(host)
 t.after(async()=>{await act(async()=>root.unmount());host.remove();delete globalThis.defaultAiRead;delete globalThis.defaultAiWorkspace})
 await act(async()=>root.render(h(NextIntlClientProvider,{locale:'zh-CN',messages,timeZone:'Asia/Shanghai'},h(NewSessionPage,{fromTeam,embedded:options.embedded,projectId:options.projectId}))))
 return {host,load:async()=>act(async()=>resolve({defaultRuntime:'codex'})),selected:()=>[...host.querySelectorAll('[data-slot="new-session-ai"][aria-pressed="true"]')].map(x=>x.dataset.ai)}
}
test('normal session replaces the selected AI instead of forming a group',async t=>{
 const view=await mount(t);await view.load()
 await act(async()=>view.host.querySelector('[data-ai="claude"]').click())
 assert.deepEqual(view.selected(),['claude'])
 await act(async()=>view.host.querySelector('[data-ai="codex"]').click())
 assert.deepEqual(view.selected(),['codex'])
})
test('the global AI default preselects the ordinary session page',async t=>{
 const view=await mount(t);assert.deepEqual(view.selected(),[])
 await view.load();assert.deepEqual(view.selected(),['codex'])
})
test('a late preference never replaces a manual selection or a deliberate deselection',async t=>{
 const view=await mount(t)
 const claude=view.host.querySelector('[data-ai="claude"]')
 await act(async()=>claude.click());await act(async()=>claude.click())
 await view.load();assert.deepEqual(view.selected(),[])
})
test('discussion entry retains DSH all-members selection instead of the single default',async t=>{
 const view=await mount(t,true);await view.load();assert.deepEqual(view.selected(),['codex','claude'])
})

const sample = (runtime, id=runtime) => ({catalog:{runtime,models:[{id,displayName:id,selectionId:'sel-'+id,reasoningItems:[],metadata:{}}]}})
test('replacement catalog wins even if the cancelled request completes last',async t=>{
 const view=await mount(t)
 const pending=[]
 dashboardApi.getConnectorRuntimeModelCatalog.mock.mockImplementation((_,device,runtime,signal)=>new Promise(resolve=>pending.push({resolve,signal,runtime})))
 const toggle=ai=>act(async()=>view.host.querySelector('[data-slot="new-session-ai"][data-ai="'+ai+'"]').click())
 await toggle('codex');await toggle('codex');await toggle('claude')
 assert.ok(pending[0].signal.aborted)
 await act(async()=>pending.at(-1).resolve(sample('claude','new-model')))
 await act(async()=>pending[0].resolve(sample('codex','stale')))
 assert.equal(view.host.querySelector('select').value,'new-model')
 assert.doesNotMatch(view.host.textContent,/stale|读取模型…/)
})
test('empty, disabled, wrong provider, offline and timeout recover through refresh',async t=>{
 const view=await mount(t)
 const disabled=sample('codex');disabled.catalog.models[0].enabled=false
 const answers=[{catalog:{models:[]}},disabled,sample('claude'),Error('offline'),Error('timeout'),sample('codex','recovered')]
 dashboardApi.getConnectorRuntimeModelCatalog.mock.mockImplementation(async()=>{
   const answer=answers.shift()
   if(answer instanceof Error)throw answer
   return answer
 })
 await view.load()
 for(let i=0;i<5;i++){
   assert.equal(view.host.querySelector('select').disabled,true)
   assert.doesNotMatch(view.host.textContent,/读取模型…/)
   await act(async()=>[...view.host.querySelectorAll('button')].find(b=>b.textContent==='刷新模型').click())
 }
 assert.equal(view.host.querySelector('select').value,'recovered')
})

const connectors = [
  {id: 'first', name: 'First', status: 'online'},
  {id: 'second', name: 'Second', status: 'online'},
  {id: 'offline', name: 'Offline', status: 'offline'},
]
const project = {id: 'project', name: 'Project', workspacePath: '/work', connectorId: 'second'}
async function catalog(_, device, runtime) {
  const model = (id, levels) => ({
    id, displayName: id, metadata: {}, reasoningItems: levels.map(level => ({
      id: level, displayName: level, selectionId: [device, id, level].join('/'), metadata: {},
    })),
  })
  const models = [model(runtime, device === 'second' ? ['low', 'high'] : ['low'])]
  if (device === 'second') models.push(model(runtime + '-new', ['medium', 'max']))
  return {catalog: {runtime, models}}
}
const click = element => act(async () => element.click())
const button = (host, text) => [...host.querySelectorAll('button')].find(b => b.textContent === text)
const gitKind = host => host.querySelector('[data-slot=workspace-git-status]')?.dataset.kind

test('directory hints never certify a repository or treat missing metadata as a plain folder', () => {
  for (const type of ['directory', 'file']) {
    assert.equal(directoryHint({entries:[{name:'.git', type}]}).kind, 'marker')
  }
  assert.equal(directoryHint({entries:[{name:'.git', type:'symlink'}]}).kind, 'unknown')
  assert.equal(directoryHint({entries:[], truncated:true}).kind, 'unknown')
  assert.equal(directoryHint({entries:[{name:'.github', type:'directory'}]}).kind, 'unverified')
  assert.equal(projectHint({kind:'repository',root:'C:\\Work'}, 'c:/work/').kind, 'repository')
  assert.equal(projectHint({kind:'repository',root:'/work'}, '/work-dir').kind, 'unknown')
  assert.equal(projectHint({kind:'folder',root:'/work',reason:'git_check_failed'}, '/work').kind, 'unknown')
})

async function openFolders(t, projects, list) {
  const {host, load} = await mount(t, false, {connectors, catalog, projects})
  t.mock.method(dashboardApi, 'connectorFsList', async (_,device,{root}) => ({result:await list(root)}))
  await load()
  await click(button(host, messages.pages.newSession.next))
  await click(host.querySelector('[data-connector=second]'))
  await click(button(host, messages.pages.newSession.next))
  return host
}

test('selection checks the 31st folder immediately without registering a project', async t => {
  const entries = Array.from({length:31}, (_, i) => ({name:String(i),path:'/work/'+i,type:'directory'}))
  const host = await openFolders(t, [], root => {
    if (root === '~') return {path:'/work',entries}
    return {path:root,entries:root === '/work/30' ? [{type:'directory',name:'.git'}] : []}
  })
  await click(host.querySelector('[data-path="/work/30"]'))
  assert.equal(gitKind(host), 'marker')
  assert.equal(host.querySelector('[data-path="/work/30"]').dataset.git, 'true')
  await click(host.querySelector('[data-path="/work/0"]'))
  assert.equal(gitKind(host), 'unverified')
})

test('the device verifies registered paths, ignores late results and offers retry on failure', async t => {
  const other = {...project,id:'nested',workspacePath:'/work/src'}
  const entries = [{name:'src',path:'/work/src',type:'directory'}]
  const host = await openFolders(t, [other, project], root => ({path:root === '~' ? '/work' : root,entries:root === '~' ? entries : []}))
  let finish
  const status = t.mock.method(projectGitApi, 'status', async (_,id) => {
    if (id === project.id) return new Promise(resolve => {finish=resolve})
    throw Error('offline')
  })
  await click(host.querySelector('[data-slot=folder-use-current]'))
  assert.equal(gitKind(host), 'checking')
  assert.equal(button(host, messages.pages.newSession.next).disabled, false)
  await click(host.querySelector('[data-path="/work/src"]'))
  assert.equal(gitKind(host), 'unknown')
  await act(async () => finish({kind:'folder',root:'/work'}))
  assert.equal(gitKind(host), 'unknown')
  status.mock.mockImplementation(async () => ({kind:'repository',root:'/work'}))
  await click(button(host, messages.pages.newSession.retryGit))
  assert.equal(gitKind(host), 'subdirectory')
  assert.match(host.querySelector('[data-slot=workspace-git-status]').textContent, /\/work/)
  await click(button(host, messages.pages.newSession.next))
  assert.equal(gitKind(host), 'subdirectory')
  assert.deepEqual(status.mock.calls.map(c => c.arguments[1]), ['project','nested','nested'])
})

test('a fixed project uses device Git status even without a visible .git directory, and typing never polls', async t => {
  const status = t.mock.method(projectGitApi,'status',async () => ({kind:'repository',root:'/work'}))
  const {host,load} = await mount(t,false,{connectors,catalog,projects:[project],projectId:project.id})
  await load()
  await click(button(host, messages.pages.newSession.next))
  assert.equal(gitKind(host), 'repository')
  const message = host.querySelector('textarea')
  await act(async () => {
    Object.getOwnPropertyDescriptor(window.HTMLTextAreaElement.prototype,'value').set.call(message,'Hello')
    message.dispatchEvent(new Event('input',{bubbles:true}))
  })
  assert.equal(status.mock.callCount(), 1)
})
function assertNoConfig(host) {
  assert.equal(host.querySelector('[data-slot=new-session-config], [data-slot=new-session-model], [role=slider], [data-slot=persistent-mode], [data-slot=new-session-speak-mode]'), null)
  assert.equal(button(host, messages.pages.newSession.refreshModels), undefined)
}
const change = (select, value) => act(async () => {
  select.value = value
  select.dispatchEvent(new Event('change', {bubbles: true}))
})
const raiseEffort = slider => act(async () => {
  slider.dispatchEvent(new window.KeyboardEvent('keydown', {key: 'ArrowRight', bubbles: true}))
})
async function submit(host) {
  const message = host.querySelector('textarea')
  await act(async () => {
    Object.getOwnPropertyDescriptor(window.HTMLTextAreaElement.prototype, 'value').set.call(message, 'Hello')
    message.dispatchEvent(new Event('input', {bubbles: true}))
  })
  const create = button(host, messages.pages.newSession.create)
  assert.equal(create.disabled, false)
  await click(create)
}

test('discussion sliders show sparks only at the last available effort and clear them on return', async t => {
  const levels = {
    claude: ['low', 'medium', 'high', 'xhigh', 'max'],
    codex: ['low', 'medium', 'high', 'xhigh', 'max', 'ultra', 'persistent'],
  }
  const {host, load} = await mount(t, true, {catalog: async (_, device, runtime) => {
    const response = sample(runtime)
    response.catalog.models[0].reasoningItems = levels[runtime].map(id => ({
      id, displayName: id === 'xhigh' ? 'Extra high' : id, selectionId: runtime + '/' + id, metadata: {},
    }))
    return response
  }})
  await load()
  for (const [runtime, efforts] of Object.entries(levels)) {
    const card = host.querySelector('[data-slot=new-session-ai-config][data-ai=' + runtime + ']')
    const slider = card.querySelector('[role=slider]')
    const hasSparks = () => Boolean(slider.querySelector('.effort-spark'))
    const regular = efforts.filter(id => id !== 'persistent')
    assert.equal(slider.getAttribute('aria-valuemax'), String(regular.length))
    for (const [index, id] of regular.entries()) {
      if (index) await raiseEffort(slider)
      assert.equal(hasSparks(), index === regular.length - 1, runtime + '/' + id)
    }
    const toggle = card.querySelector('[data-slot=persistent-mode]')
    if (runtime === 'codex') {
      assert.equal(card.querySelector('select').nextElementSibling, toggle)
      assert.equal(toggle.getAttribute('aria-label'), 'Persistent')
      await act(async () => toggle.focus())
      assert.equal(document.querySelector('[role=tooltip]')?.textContent, 'Persistent')
      await act(async () => toggle.blur())
      await raiseEffort(slider)
      assert.equal(slider.getAttribute('aria-valuetext'), 'ultra')
      assert.equal(hasSparks(), true)
      await click(toggle)
      assert.equal(toggle.getAttribute('aria-pressed'), 'true')
      assert.ok(slider.querySelector('[data-slot=persistent-track] .effort-spark'))
      assert.ok(slider.querySelector('[data-slot=persistent-track] svg'))
      assert.equal(slider.getAttribute('aria-valuetext'), 'Persistent')
      await click(toggle)
      assert.equal(slider.querySelector('[data-slot=persistent-track]'), null)
      assert.equal(slider.getAttribute('aria-valuetext'), 'ultra')
      assert.equal(hasSparks(), true)
      await click(toggle)
      await act(async () => slider.dispatchEvent(new window.KeyboardEvent('keydown', {key: 'End', bubbles: true})))
      assert.equal(toggle.getAttribute('aria-pressed'), 'false')
      assert.equal(hasSparks(), true)
    } else {
      assert.equal(toggle, null)
    }
    await act(async () => slider.dispatchEvent(new window.KeyboardEvent('keydown', {key: 'ArrowLeft', bubbles: true})))
    assert.equal(hasSparks(), false)
  }
})

test('Persistent only targets supporting devices and sends the device selection id', async t => {
  const {host,load} = await mount(t,false,{embedded:true,connectors,catalog:async (...args) => {
    const response = await catalog(...args)
    if (args[1] === 'second') response.catalog.models[0].reasoningItems.push({
      id:'persistent', displayName:'persistent', selectionId:'second/codex/persistent', metadata:{},
    })
    return response
  }})
  Object.assign(globalThis.defaultAiWorkspace, {
    resolveProject: async () => project, refreshData: async () => {}, openSession: () => {},
  })
  const send = t.mock.method(dashboardApi, 'createAndStartSession', async () => ({session: {id:'new'}}))
  t.mock.method(dashboardApi, 'connectorFsList', async () => ({result: {entries: [], path: '/work'}}))
  await load()
  const toggle = () => host.querySelector('[data-slot=persistent-mode]')
  await click(toggle())
  await change(host.querySelector('select'), 'codex-new')
  assert.equal(toggle(),null)
  await change(host.querySelector('select'), 'codex')
  assert.equal(toggle().getAttribute('aria-pressed'),'false')
  await click(toggle())
  const next = () => click(button(host, messages.pages.newSession.next))
  await next()
  assertNoConfig(host)
  assert.equal(host.querySelector('[data-connector=first]').disabled,true)
  await click(host.querySelector('[data-connector=second]'))
  await next()
  await click(host.querySelector('[data-slot=folder-use-current]'))
  await next()
  await submit(host)
  assert.equal(send.mock.calls[0].arguments[1].selections.model,'second/codex/persistent')
})

test('home lists every online model and effort, then sends only the selected device ID', async t => {
  const {host, load} = await mount(t, false, {connectors, catalog, embedded: true})
  Object.assign(globalThis.defaultAiWorkspace, {
    resolveProject: async () => project, refreshData: async () => {}, openSession: () => {},
  })
  const send = t.mock.method(dashboardApi, 'createAndStartSession', async () => ({session: {id: 'new'}}))
  t.mock.method(dashboardApi, 'connectorFsList', async () => ({result: {entries: [], path: '/work'}}))
  await load()
  assert.equal(button(host, messages.pages.newSession.back), undefined)
  assert.deepEqual([...host.querySelector('select').options].map(o => o.value), ['codex', 'codex-new'])
  assert.equal(host.querySelector('[role=slider]').getAttribute('aria-valuemax'), '2')
  assert.deepEqual(dashboardApi.getConnectorRuntimeModelCatalog.mock.calls.map(c => c.arguments[1]), ['first', 'second'])
  await raiseEffort(host.querySelector('[role=slider]'))
  const next = () => button(host, messages.pages.newSession.next)
  const previous = () => button(host, messages.pages.newSession.previous)
  assert.equal(previous().disabled, true)
  await click(next())
  assertNoConfig(host)
  assert.equal(previous().disabled, false)
  assert.equal(host.querySelector('[data-connector=first]').disabled, true)
  await click(host.querySelector('[data-connector=first]'))
  assert.equal(next().disabled, true)
  await click(host.querySelector('[data-connector=second]'))
  assertNoConfig(host)
  await click(previous())
  assert.equal(host.querySelector('[role=slider]').getAttribute('aria-valuetext'), 'high')
  await click(next())
  await click(next())
  assertNoConfig(host)
  await click(host.querySelector('[data-slot=folder-use-current]'))
  await click(next())
  assertNoConfig(host)
  await submit(host)
  assert.equal(send.mock.calls[0].arguments[1].selections.model, 'second/codex/high')
})

for (const fixed of [false, true]) {
  test('switching AI submits a single session ' + (fixed ? 'in an existing project' : 'after choosing a folder'), async t => {
    const {host, load} = await mount(t, false, {
      connectors, catalog, ...(fixed ? {projects: [project], projectId: project.id} : {}),
    })
    Object.assign(globalThis.defaultAiWorkspace, {
      resolveProject: async () => project, refreshData: async () => {}, openSession: () => {},
    })
    t.mock.method(dashboardApi, 'connectorFsList', async () => ({result: {entries: [], path: '/work'}}))
    const create = t.mock.method(committeesApi, 'create', async () => ({id:'team'}))
    const send = t.mock.method(dashboardApi, 'createAndStartSession', async () => ({session: {id:'new'}}))
    await load()
    await click(host.querySelector('[data-slot=new-session-ai][data-ai=claude]'))
    assert.deepEqual([...host.querySelectorAll('[data-slot=new-session-ai-config]')].map(e => e.dataset.ai), ['claude'])
    await change(host.querySelector('select'), 'claude-new')
    const next = () => click(button(host, messages.pages.newSession.next))
    await next()
    if (!fixed) {
      await click(host.querySelector('[data-connector=second]'))
      await next()
      await click(host.querySelector('[data-slot=folder-use-current]'))
      await next()
    }
    await submit(host)
    assert.equal(create.mock.callCount(), 0)
    assert.equal(send.mock.callCount(), 1)
    const request = send.mock.calls[0].arguments[1]
    assert.equal(request.runtimeId, 'claude')
    assert.equal(request.selections.model, 'second/claude-new/medium')
  })
}

test('discussion keeps all member controls on the first step', async t => {
  const {host, load} = await mount(t, true, {connectors, catalog})
  Object.assign(globalThis.defaultAiWorkspace, {resolveProject: async () => project, refreshData: async () => {}, navigate: () => {}})
  t.mock.method(dashboardApi, 'connectorFsList', async () => ({result: {entries: [], path: '/work'}}))
  const create = t.mock.method(committeesApi, 'create', async () => ({id:'team'}))
  await load()
  const codex = host.querySelector('[data-slot=new-session-ai-config][data-ai=codex]')
  await change(codex.querySelector('select'), 'codex-new')
  await raiseEffort(codex.querySelector('[role=slider]'))
  await click(codex.querySelector('[data-mode=mention_only]'))
  const next = () => click(button(host, messages.pages.newSession.next))
  await next()
  assertNoConfig(host)
  assert.equal(host.querySelector('[data-connector=first]').disabled, true)
  await click(host.querySelector('[data-connector=second]'))
  assertNoConfig(host)
  await next()
  assertNoConfig(host)
  await click(host.querySelector('[data-slot=folder-use-current]'))
  await next()
  assertNoConfig(host)
  await submit(host)
  const member = create.mock.calls[0].arguments[1].members.find(m => m.runtimeId === 'codex')
  assert.deepEqual([member.model, member.effort, member.speakMode], ['codex-new','max','mention_only'])
})

test('discussion project creation sends each member’s model and effort', async t => {
  const {host, load} = await mount(t, true, {connectors, catalog, projects: [project], projectId: project.id})
  Object.assign(globalThis.defaultAiWorkspace, {refreshData: async () => {}, navigate: () => {}})
  const create = t.mock.method(committeesApi, 'create', async () => ({id:'team'}))
  await load()
  assert.ok(dashboardApi.getConnectorRuntimeModelCatalog.mock.calls.every(c => c.arguments[1] === 'second'))
  for (const runtime of ['codex', 'claude']) {
    const card = host.querySelector('[data-slot=new-session-ai-config][data-ai=' + runtime + ']')
    await change(card.querySelector('select'), runtime + '-new')
    if (runtime === 'codex') await raiseEffort(card.querySelector('[role=slider]'))
  }
  await click(button(host, messages.pages.newSession.next))
  assertNoConfig(host)
  await submit(host)
  assert.deepEqual(create.mock.calls[0].arguments[1].members.map(m => [m.runtimeId, m.model, m.effort]),
    [['codex','codex-new','max'], ['claude','claude-new','medium']])
})

test('one member finishing does not cancel the others, reopening reloads all models', async t => {
  const members = ['codex','claude'].map(runtime => ({runtime, runtimeId: runtime, name: runtime, activity:'active'}))
  const pending = []
  const requests = t.mock.method(dashboardApi, 'getConnectorRuntimeModelCatalog',
    (_, device, runtime) => new Promise(resolve => pending.push(async () => resolve(await catalog(_, device, runtime)))))
  const host = document.createElement('div')
  const root = createRoot(host)
  t.after(async () => act(async () => root.unmount()))
  const render = open => act(async () => root.render(h(NextIntlClientProvider, {locale:'zh-CN', messages, timeZone:'UTC'},
    h(TeamMemberDrawerContent, {token:'test', open, members, connectorId:'second', title:'Members', onClose:()=>{}}))))
  await render(true)
  await act(pending[0])
  await act(pending[1])
  assert.deepEqual([...host.querySelectorAll('select')].map(s => s.options.length), [2, 2])
  await render(false)
  await render(true)
  assert.equal(requests.mock.callCount(), 4)
})

test('a failed first device cannot hide a new model, and a failed refresh cannot authorize sending', async t => {
  const {host, load} = await mount(t, false, {connectors, catalog: async (...args) => {
    if (args[1] === 'first') throw new Error('unreachable')
    return catalog(...args)
  }})
  t.mock.method(dashboardApi, 'connectorFsList', async () => ({result: {entries: [], path: '/work'}}))
  await load()
  await change(host.querySelector('select'), 'codex-new')
  await click(button(host, messages.pages.newSession.next))
  await click(host.querySelector('[data-connector=second]'))
  const next = () => button(host, messages.pages.newSession.next)
  const refresh = () => button(host, messages.pages.newSession.refreshModels)
  assert.equal(next().disabled, false)
  assertNoConfig(host)
  await click(button(host, messages.pages.newSession.previous))
  const failures = []
  dashboardApi.getConnectorRuntimeModelCatalog.mock.mockImplementation(() => new Promise((_, fail) => failures.push(fail)))
  await click(refresh())
  assert.equal(next().disabled, true)
  await act(async () => { for (const fail of failures) fail(new Error('offline')) })
  assert.equal(next().disabled, true)
  assert.equal(host.querySelector('select').disabled, true)
  assert.match(host.textContent, /暂无在线设备支持/)
  dashboardApi.getConnectorRuntimeModelCatalog.mock.mockImplementation(catalog)
  await click(refresh())
  assert.equal(next().disabled, false)
  assert.equal(host.querySelector('select').value, 'codex-new')
})

test('defaults from the AI step stay fixed even when the selected device has different defaults', async t => {
  const {host, load} = await mount(t, false, {connectors, catalog: async (...args) => {
    const reply = await catalog(...args)
    if (args[1] === 'second') reply.catalog.models.reverse()
    return reply
  }})
  Object.assign(globalThis.defaultAiWorkspace, {
    resolveProject: async () => project, refreshData: async () => {}, openSession: () => {},
  })
  const send = t.mock.method(dashboardApi, 'createAndStartSession', async () => ({session: {id: 'new'}}))
  t.mock.method(dashboardApi, 'connectorFsList', async () => ({result: {entries: [], path: '/work'}}))
  await load()
  assert.equal(host.querySelector('select').value, 'codex')
  const next = () => click(button(host, messages.pages.newSession.next))
  await next()
  await click(host.querySelector('[data-connector=second]'))
  assertNoConfig(host)
  await next()
  await click(host.querySelector('[data-slot=folder-use-current]'))
  await next()
  assertNoConfig(host)
  await submit(host)
  assert.equal(send.mock.calls[0].arguments[1].selections.model, 'second/codex/low')
})
