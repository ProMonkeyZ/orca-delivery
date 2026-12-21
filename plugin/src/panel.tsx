import type {PanelContext} from "orca"
import {atom,read,set,Stack,Row,Card,Text,Button,Badge,Heading,Input,Select,plugin} from 'orca'
import type {Board,Preview,Spec,Task} from './protocol'
const board=atom<Board|null>(null), busy=atom(false), error=atom(''), message=atom('')
const creating=atom(false), repos=atom<string[]>([]), name=atom(''), repo=atom(''), base=atom('')
const entries=atom<string[]>([]), preview=atom<Preview|null>(null), history=atom(false)
const labels:Record<string,string>={creating:'创建中',working:'开发中',checking:'初验中',waiting:'待处理',review:'待验收',accepted:'已验收',cancelled:'已取消',cleaning:'回收中',closed:'已回收',unconfirmed:'待核对'}
const activity:Record<string,string>={working:'运行中',active:'活跃',inactive:'空闲',permission:'等待批准',done:'已结束'}
async function act(fn:()=>Promise<void>){
  if(read(busy))return
  set(busy,true); set(error,'');set(message,'')
  try{await fn()}catch(e){set(error,e instanceof Error?e.message:String(e))}
  finally{set(busy,false)}
}
async function refresh(){set(board,await plugin.request('delivery.board'))}
export function setup(ctx:PanelContext){
  ctx.subscriptions.push(plugin.on('delivery.changed',()=>{
    if(!read(creating)&&!read(busy)) void act(refresh)
  }))
  void act(refresh)
}
function open(id:string){return act(async()=>{await plugin.request('delivery.open',{id})})}
function clear(){
  set(creating,false);set(entries,[]);set(name,'');set(base,'');set(preview,null);set(error,'')
}
function form(){
  const items=read(entries), chosen=read(repo), branch=read(base).trim(), plan=read(preview)
  const spec:Spec={name:read(name).trim(),entries:items}
  const locked=read(busy)
  return <Stack gap="md">
    <Row justify="between"><Heading>新建工作区</Heading><Button variant="ghost" disabled={locked} onPress={()=>{clear();return act(refresh)}}>返回</Button></Row>
    <Input label="任务名" placeholder="ud-123" disabled={locked} value={read(name)} onChange={v=>{set(name,v);set(preview,null)}}/>
    <Text size="xs" muted>小写英文、数字和短横线。每个仓库单独添加基线。</Text>
    <Select label="仓库" disabled={locked} value={chosen} options={read(repos).map(r=>({value:r,label:r}))} onChange={v=>{set(repo,v);set(base,'')}}/>
    <Input label="基线分支" disabled={locked} placeholder="main 或 refs/remotes/origin/main" value={read(base)} onChange={v=>{set(base,v);set(preview,null)}}/>
    <Button variant="outline" disabled={locked||!branch||!chosen||items.some(x=>x.startsWith(chosen+'='))} onPress={()=>{
      set(entries,[...items,chosen+'='+(branch.startsWith('refs/')?branch:'refs/heads/'+branch)])
      set(base,'');set(preview,null)
    }}>加入任务</Button>
    {items.map(e=>{
      const key=e.split('=')[0], r=plan?.task.repos[key]
      return <Card key={key}><Row justify="between"><Text weight="medium">{key}</Text>
        <Button size="sm" variant="ghost" disabled={locked} onPress={()=>{set(entries,items.filter(v=>v!==e));set(preview,null)}}>移除</Button></Row>
        <Text size="xs" muted>{e.slice(key.length+1)} {r?.start.slice(0,9)}</Text>
        {r?.sourceDirty?<Text tone="warning">源仓未提交的修改不会带入</Text>:null}
      </Card>
    })}
    {plan?<Button disabled={locked} onPress={()=>act(async()=>{
      await plugin.request('delivery.start',{...spec,hashes:items.map(e=>plan.task.repos[e.split('=')[0]].start)},{timeoutMs:120000})
      clear();set(message,'已创建工作区，请进入后交办需求');await refresh()
    })}>确认创建 · {items.length} 个仓库</Button>:
    <Button disabled={locked||!!branch||!items.length||!spec.name} onPress={()=>act(async()=>set(preview,await plugin.request('delivery.plan',spec)))}>预览基线</Button>}
    <Text size="xs" muted>仅创建 Orca 工作区与任务分支，不启动 Agent。</Text>
  </Stack>
}
function taskCard(t:Task){
  return <Card key={t.id}>
    <Row justify="between" wrap><Text weight="semibold">{t.id}</Text>
      <Badge tone={t.status==='review'?'success':t.status==='waiting'||t.status==='unconfirmed'?'warning':'accent'}>{labels[t.status]||t.status}</Badge></Row>
    <Text size="xs" muted>{t.repos.join(' · ')}</Text>
    {t.activity?<Text size="xs">Agent · {activity[t.activity]||t.activity}</Text>:null}
    {t.last?<Text size="xs" tone={t.last.exit===0?'success':'danger'}>{t.last.label} · {t.last.exit===0?'通过':'失败'} · {t.last.seconds}s</Text>:null}
    {t.report?<Text size="xs" muted>验收报告已生成</Text>:null}
    {t.workspace?<Button variant="outline" size="sm" disabled={read(busy)} onPress={()=>open(t.id)}>进入工作区</Button>:
      t.status==='closed'?null:<Text size="xs" muted>{t.native?'暂未匹配 Orca 工作区':t.directory}</Text>}
  </Card>
}
export default function Panel(){
  const b=read(board), all=b?.tasks||[], active=all.filter(t=>t.status!=='closed'), closed=all.filter(t=>t.status==='closed')
  const locked=read(busy)
  return <Stack gap="md">
    {read(creating)?form():<Stack gap="md">
      <Row justify="between"><Heading>研发交付</Heading><Button size="sm" variant="ghost" disabled={locked} onPress={()=>act(refresh)}>刷新</Button></Row>
      <Text size="xs" muted>Git · 本机</Text>
      {b?<Card><Row justify="between" wrap>
        <Badge tone="accent">{active.length} 项未回收</Badge><Text size="xs">{active.filter(t=>t.status==='review').length} 项待验收</Text>
      </Row><Text size="xs" muted>可用 {b.disk.freeGiB} GiB · 并发上限 {b.disk.parallel}</Text></Card>:null}
      <Row wrap><Button disabled={locked} onPress={()=>act(async()=>{
        const list=await plugin.request('delivery.repos');set(repos,list);set(repo,list[0]||'');set(creating,true)
      })}>新建工作区</Button>
      {b?.home?<Button variant="outline" disabled={locked} onPress={()=>open('@home')}>主项目</Button>:null}</Row>
      {b?.warning?<Text tone="warning">{b.warning}</Text>:null}
      {b&&!active.length?<Card title="暂无进行中的需求"><Text muted>在主项目中向 Codex 提出需求，或手动选择仓库创建工作区。</Text></Card>:null}
      {active.map(taskCard)}
      {closed.length?<Button variant="ghost" onPress={()=>set(history,!read(history))}>{read(history)?'收起历史':'已回收'} · {closed.length}</Button>:null}
      {read(history)?closed.slice(0,20).map(taskCard):null}
    </Stack>}
    {locked?<Text muted>处理中…</Text>:null}
    {read(error)?<Text tone="danger">{read(error)}</Text>:null}
    {read(message)?<Text tone="success">{read(message)}</Text>:null}
  </Stack>
}
