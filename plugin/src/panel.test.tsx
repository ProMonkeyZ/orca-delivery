import {test,assert,mount,mockHost} from 'orca/testing'
import * as panel from './panel'
test('preview before creation and refresh on change',async()=>{
  let made=0
  const host=mockHost({requests:{
    'delivery.board':()=>({root:'/',tasks:[],disk:{freeGiB:92,parallel:3}}),
    'delivery.repos':()=>['backend/api'],
    'delivery.plan':()=>({task:{repos:{'backend/api':{start:'a'.repeat(40),sourceDirty:true}}}}),
    'delivery.start':s=>{assert.deepEqual(s.hashes,['a'.repeat(40)]);made++;return {ok:true}}
  }})
  const view=await mount(panel,{host})
  await view.press({text:'新建工作区'})
  await view.type({label:'任务名'},'ud-12')
  await view.type({label:'基线分支'},'main')
  await view.press({text:'加入任务'})
  await view.press({text:'预览基线'})
  assert.equal(made,0)
  assert.ok(view.find({text:/未提交/}))
  await view.press({text:/确认创建/})
  assert.equal(made,1)
  await view.post('delivery.changed',{changed:true})
  assert.deepEqual(view.errors,[])
  await view.unmount()
})
