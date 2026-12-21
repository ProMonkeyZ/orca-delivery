"""Standalone CLI and the small, read-only snapshot used by Orca."""
import json, os, shutil, sys, subprocess
from pathlib import Path
import delivery as d
import check

def snapshot():
    rows=[]
    for t in sorted(d.tasks(),key=lambda x:x['updated'],reverse=True):
        log=d.safe(d.STATE/(t['id']+'.checks.jsonl'))
        last=None
        if log.is_file():
            with log.open('rb') as f:
                f.seek(max(0,log.stat().st_size-8192))
                for line in reversed(f.readlines()):
                    try:
                        event=json.loads(line)
                        last={k:event[k] for k in ('label','exit','seconds')}
                        break
                    except (ValueError,KeyError,TypeError):
                        continue
        rows.append(dict(id=t['id'],status=t['status'],repos=list(t['repos']),
                         directory=t['directory'],native='orca' in t,last=last,
                         report=(d.STATE/(t['id']+'.md')).is_file()))
    return dict(tasks=rows,root=str(d.ROOT),disk=d.disk())

def repos():
    return sorted(str(p.relative_to(d.ROOT)) for group in ['backend','clients','frontend']
                  if (d.ROOT/group).is_dir() and not (d.ROOT/group).is_symlink()
                  for p in (d.ROOT/group).iterdir() if not p.is_symlink() and
                  d.REPO.fullmatch(str(p.relative_to(d.ROOT))) and (p/'.git').exists())

def main():
    args=sys.argv[1:]
    if not args or args[0] in ['-h','--help']:
        print("""drama 0.1 · 本地研发任务
  doctor | repos | list | dashboard | status TASK
  plan|start TASK REPO=refs/heads/BRANCH ... [--backend git|orca]
  check TASK REPO LABEL PROGRAM [ARG ...]
  verify TASK | mark TASK working|checking|review|waiting|accepted|cancelled
  clean TASK [--apply] | recover TASK WORKSPACE_ID
CLI 默认 git。清理默认只预览。验证报告路径见 status。""")
        return
    cmd=args[0]
    if cmd=='dashboard':return snapshot()
    if cmd=='repos':return repos()
    if cmd=='doctor':
        details=dict(project=str(d.ROOT),exists=d.ROOT.is_dir(),git=shutil.which('git'),
                     python=sys.version.split()[0],registry=str(d.STATE))
        if d.ROOT.is_dir():details.update(disk=d.disk(),repositories=len(repos()))
        try:
            d.native.compatible()
            details['orca']='版本匹配'
        except (OSError,ValueError,subprocess.SubprocessError) as e:
            details['orca']=str(e)
        return details
    if cmd=='check':
        if len(args)<5:sys.exit('drama check TASK REPO LABEL PROGRAM [ARGS...]')
        sys.exit(check.run(*args[1:4],args[4:]))
    if cmd=='status':sys.argv[1]='show'
    if cmd in ('plan','start') and not any(a=='--backend' or a.startswith('--backend=') for a in args):
        sys.argv.extend(['--backend','git'])
    return d.main()

def run():
    try:
        value=main()
        if value is not None:print(json.dumps(value,ensure_ascii=False,indent=2))
    except (OSError,ValueError,subprocess.SubprocessError,KeyError) as ex:
        sys.exit(f'停止，保留现状。{ex}')
