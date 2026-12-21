import type { OrcaWorkerApi } from 'orca/worker'
import type { Board, Preview, Spec } from './protocol'
import { execFile } from 'node:child_process'
import { homedir } from 'node:os'

import { watch } from 'node:fs'
let watcher:ReturnType<typeof watch>|undefined
let timer:ReturnType<typeof setTimeout>|undefined
export function deactivate(){
  watcher?.close()
  watcher=undefined
  clearTimeout(timer)
}
const entry = homedir() + '/.local/bin/drama'
function engine<T>(args:string[]):Promise<T> {
  return new Promise((resolve,reject)=>{
    execFile('/usr/bin/python3',['-I',entry,...args],{timeout:110000,encoding:'utf8',cwd:homedir()},(err,out,stderr)=>{
      if(err) return reject(new Error(stderr.trim().slice(-280) || '本地引擎未响应，请刷新并核对任务'))
      try {resolve(JSON.parse(out))} catch {reject(new Error('无法读取引擎输出'))}
    })
  })
}
export function validate(spec:Spec) {
  if(!spec || typeof spec.name!=='string' || !/^[a-z0-9][a-z0-9-]{0,60}$/.test(spec.name)
     || !Array.isArray(spec.entries) || !spec.entries.length || spec.entries.length>37
     || spec.entries.some(e=>typeof e!=='string' || !/^(clients|backend|frontend)\/[A-Za-z0-9][A-Za-z0-9._-]*=refs\/(heads|remotes)\/[^\s]+$/u.test(e))
     || new Set(spec.entries.map(e=>e.split('=')[0])).size!==spec.entries.length)
    throw new Error('请检查任务名、仓库及基线')
  return [spec.name,...spec.entries,'--backend','orca']
}
export default function activate(orca:OrcaWorkerApi) {
  try {
    watcher=watch(homedir()+'/.local/state/drama-delivery',{persistent:false},(_,file)=>{
      if(file && !/\.(json|jsonl|md)$/.test(file))return
      clearTimeout(timer)
      timer=setTimeout(()=>orca.panels.post('delivery.changed',{changed:true}),300)
    })
    watcher.on('error',deactivate)
  } catch { orca.log('未开启目录监听，可手动刷新') }
  async function board():Promise<Board> {
    const b=await engine<Board>(['dashboard'])
    try {
      const {workspaces,truncated}=await orca.host.call('workspace.list',{includeStatus:true})
      const local=workspaces.filter(w=>!w.hostId || w.hostId==='local')
      const home=local.find(w=>w.path===b.root); if(home)b.home=home.id
      for(const t of b.tasks) {
        const w=local.find(w=>w.path===t.directory)
        if(w && t.native && t.status!=='closed'){ t.workspace=w.id;if(w.status)t.activity=w.status.state }
      }
      if(truncated)b.warning='工作区列表不完整'
    } catch { b.warning='Orca 工作区暂不可用，仍可查看本地任务' }
    return b
  }
  orca.panels.handle('delivery.board',board)
  orca.panels.handle('delivery.repos',()=>engine<string[]>(['repos']))
  orca.panels.handle('delivery.plan',s=>engine<Preview>(['plan',...validate(s)]))
  orca.panels.handle('delivery.start',async s=>{
    const args=validate(s)
    if(!Array.isArray(s.hashes)||s.hashes.length!==s.entries.length||s.hashes.some(h=>typeof h!=='string'||!/^[a-f0-9]{40,64}$/.test(h))) throw new Error('请重新预览')
    await engine(['start',...args,'--expect',s.hashes.join(',')])
    return {ok:true}
  })
  orca.panels.handle('delivery.open',async ({id})=>{
    const b=await board()
    const workspaceId=id==='@home'?b.home:b.tasks.find(t=>t.id===id)?.workspace
    if(!workspaceId) throw new Error('未找到对应工作区，请刷新')
    return orca.host.call('workspace.open',{workspaceId})
  })
}
