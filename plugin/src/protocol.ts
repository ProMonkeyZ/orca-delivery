export type Spec = {name:string; entries:string[]}
export type Task = {
  id:string; status:string; repos:string[]; directory:string|null; native:boolean
  last:{label:string;exit:number;seconds:number}|null; report:boolean
  workspace?:string; activity?:string
}
export type Board = {tasks:Task[];root:string;disk:{freeGiB:number;parallel:number}; home?:string; warning?:string}
export type Preview = {task:{repos:Record<string,{start:string; sourceDirty:boolean}>}}
declare module 'orca' {
  interface PluginPanelEvents { "delivery.changed":{changed:boolean} }
  interface PluginRequests {
    'delivery.board': {output:Board}
    'delivery.repos': {output:string[]}
    'delivery.plan': {input:Spec; output:Preview}
    'delivery.start': {input:Spec & {hashes:string[]};output:{ok:boolean}}
    'delivery.open': {input:{id:string}; output:{opened:true}}
  }
}
