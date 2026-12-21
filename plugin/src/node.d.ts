// Minimal worker Node surface; Orca transpiles without npm runtime dependencies.
declare module 'node:os' { export function homedir():string }
declare module 'node:fs' {
  export function watch(path:string, options:{persistent:boolean}, cb:(event:string,file:string|null)=>void):{
    close():void
    on(event:'error',fn:()=>void):void
  }
}
declare module 'node:child_process' {
  export function execFile(path:string,args:string[],options:{timeout:number;encoding:'utf8';cwd:string},
    callback:(err:Error|null,stdout:string,stderr:string)=>void):void
}
