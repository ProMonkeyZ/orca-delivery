#!/usr/bin/env python3
"""Local task registry. No network, pushes, implicit merges or forced removals."""
import argparse, fcntl, json, os, re, shutil, subprocess, sys, tempfile, time
from pathlib import Path
import orca_native as native

CONFIG = Path.home()/'.config/drama-delivery/root'
ROOT = Path(CONFIG.read_text().strip()).expanduser() if CONFIG.is_file() else Path.home()/'Workspace/example'
if not ROOT.is_absolute() or ROOT.resolve()!=ROOT:
    raise ValueError('项目根目录必须为不含软链接的绝对路径')
STATE = Path.home()/'.local/state/drama-delivery'
WORK = ROOT/'.worktrees/delivery'
SLUG = re.compile('[a-z0-9][a-z0-9-]{0,60}')
REPO = re.compile(r'(clients|backend|frontend)/[A-Za-z0-9][A-Za-z0-9._-]*')

def require(ok, message):
    if not ok:
        raise ValueError(message)

def git(d, *args):
    return subprocess.check_output(['git','--no-optional-locks','-C',str(d),*args],
                                   text=True, timeout=180).strip()

def safe(p):
    require(p.resolve()==p, f'路径含链接，停止 {p}')
    return p

def disk():
    free=shutil.disk_usage(ROOT).free/2**30
    return {'freeGiB':round(free,2),'parallel':3 if free>=80 else 2 if free>=50 else 1 if free>=30 else 0}

def save(t):
    t['updated']=int(time.time())
    path=STATE/(t['id']+'.json')
    with tempfile.NamedTemporaryFile('w',dir=STATE,delete=False) as f:
        json.dump(t,f,indent=2,ensure_ascii=False)
    os.replace(f.name,path)

def load(name):
    require(SLUG.fullmatch(name),'无效任务名')
    t=json.loads(safe(STATE/(name+'.json')).read_text())
    require(t['id']==name,'登记不一致')
    return t

def tasks():
    return [load(p.stem) for p in sorted(STATE.glob('*.json'))]

def paths(name,repo,t=None):
    require(REPO.fullmatch(repo),f'仅支持业务仓库 {repo}')
    src=safe(ROOT/repo)
    dst=safe(Path(t['directory'])/repo if t and 'orca' in t else WORK/name/repo)
    require(git(src,'rev-parse','--show-toplevel')==str(src),'源目录不是独立仓库')
    return src,dst

def branch(name):
    return 'delivery/'+name

def plan(name,specs):
    require(SLUG.fullmatch(name),'任务名用小写字母、数字和短横线')
    require(not (STATE/(name+'.json')).exists() and not (WORK/name).exists(),'任务已存在，使用 show')
    t={'id':name,'status':'creating','repos':{},'branch':branch(name),'directory':str(WORK/name),
       'report':str(STATE/(name+'.md'))}
    for spec in specs:
        repo,sep,base=spec.partition('=')
        require(sep and base.startswith(('refs/heads/','refs/remotes/')),'需指定完整基线引用')
        src,dst=paths(name,repo)
        require(repo not in t['repos'] and not dst.exists(),'重复仓库或已有目录')
        git(src,'check-ref-format',base)
        sha=git(src,'rev-parse','--verify',base+'^{commit}')
        require(not git(src,'branch','--list',branch(name)),'任务分支已存在')
        t['repos'][repo]={'base':base,'start':sha,'created':False,'removed':False,
                          'sourceDirty':bool(git(src,'status','--porcelain'))}
    return t

def create(t):
    cap=disk()['parallel']
    active=sum(x['status'] in ('creating','working','checking') for x in tasks())
    require(active<cap,'空间不足或并发已满，请先复核现有任务')
    name=t['id']
    if 'orca' in t:
        t['status']='unconfirmed'
        save(t)
        try:
            attach(t,native.request(t))
        except (OSError, ValueError, subprocess.SubprocessError, KeyError, TypeError):
            t['status']='unconfirmed'
            save(t)
            raise
        return
    safe(WORK/name).mkdir(parents=True)
    save(t)
    for repo,r in t['repos'].items():
        src,dst=paths(name,repo)
        dst.parent.mkdir(exist_ok=True)
        git(src,'worktree','add','-b',branch(name),str(dst),r['start'])
        r['created']=True
        save(t)
    t['status']='working'
    save(t)

def attach(t,w):
    native.bind(t,w,ROOT)
    save(t)
    native.validate(t,ROOT)
    for repo,r in t['repos'].items():
        r['created']=True
        _,dst=inspect(t,repo)
        require(git(dst,'rev-parse','HEAD')==r['start'],'Orca 实际基线与登记不同')
    t['status']='working'
    save(t)

def inspect(t,repo):
    r=t['repos'][repo]
    src,dst=paths(t['id'],repo,t)
    require(r['created'] and not r['removed'] and (dst/'.git').is_file(),'非有效任务工作树')
    require(git(dst,'rev-parse','--show-toplevel')==str(dst),'工作区路径不符')
    require(git(dst,'rev-parse','--path-format=absolute','--git-common-dir')==
            git(src,'rev-parse','--path-format=absolute','--git-common-dir'),'源仓库不符')
    require(git(dst,'symbolic-ref','HEAD')=='refs/heads/'+branch(t['id']),'已切换分支')
    return src,dst

def verify(t):
    results={}
    for repo,r in t['repos'].items():
        src,dst=inspect(t,repo)
        git(dst,'diff','--check',r['start'])
        results[repo]={'head':git(dst,'rev-parse','HEAD'),
            'diff':git(dst,'diff','--stat',r['start']),
            'status':git(dst,'status','--porcelain')}
    return results

def preflight(t):
    pending=[]
    require(t['status'] in ('accepted','cancelled','cleaning'),'只回收已验收或已取消任务')
    for repo,r in t['repos'].items():
        if r['removed']:
            continue
        if not r['created']:
            src,dst=paths(t['id'],repo,t)
            require(not dst.exists() and not git(src,'branch','--list',branch(t['id'])),'创建中断，需人工核对')
            continue
        src,dst=inspect(t,repo)
        require(not Path(git(dst,'rev-parse','--absolute-git-dir'),'locked').exists(),f'{repo} 工作树被锁定')
        require(not git(dst,'clean','--dry-run','-dx'),f'{repo} 存在额外文件，保留')
        require(not git(dst,'status','--porcelain','--ignored','--untracked-files=all','--ignore-submodules=none'),
                f'{repo} 有改动、未跟踪或忽略文件，保留')
        require(not any(line[:1].islower() or line.startswith('S ') for line in git(dst,'ls-files','-v').splitlines()),
                '存在跳过检查的文件，保留')
        for marker in ('MERGE_HEAD','CHERRY_PICK_HEAD','REVERT_HEAD','rebase-merge','rebase-apply','BISECT_LOG','sequencer'):
            require(not Path(git(dst,'rev-parse','--path-format=absolute','--git-path',marker)).exists(),'Git 操作未结束')
        head=git(dst,'rev-parse','HEAD')
        if t.get('outcome',t['status'])=='cancelled':
            require(head==r['start'],f'{repo} 存在独立提交，保留')
        else:
            require(head==r.get('acceptedHead'),f'{repo} 验收后提交已变化')
            git(src,'merge-base','--is-ancestor',head,r['base'])
        pending.append((repo,src,dst))
    return pending

def clean(t,apply):
    if 'orca' in t:
        native.check_extras(t,ROOT,native.validate(t,ROOT))
    pending=preflight(t)
    if not apply:
        return {'eligible':[str(d) for _,_,d in pending],'preview':True}
    t.setdefault('outcome',t['status'])
    t['status']='cleaning'
    save(t)
    if 'orca' in t:
        preflight(t)
        native.remove(t,ROOT,git)
        for r in t['repos'].values():r['removed']=True
        t['status']='closed'
        save(t)
        return t
    for repo,src,dst in pending:
        preflight(t)
        git(src,'worktree','remove',str(dst))
        require(not dst.exists() and 'worktree '+str(dst) not in git(src,'worktree','list','--porcelain').splitlines(), '回收未完成')
        t['repos'][repo]['removed']=True
        save(t)
    for p in [WORK/t['id']/k for k in ('frontend','backend','clients')]+[WORK/t['id']]:
        if safe(p).is_dir():
            p.rmdir()
    t['status']='closed'
    save(t)
    return t

def main():
    parser=argparse.ArgumentParser()
    sub=parser.add_subparsers(dest='cmd',required=True)
    for cmd in ('list','plan','start','show','verify','mark','clean','recover'):
        p=sub.add_parser(cmd)
        if cmd!='list': p.add_argument('name')
        if cmd in ('plan','start'):
            p.add_argument('repos',nargs='+')
            p.add_argument('--backend',choices=['orca','git'],default='orca')
        if cmd=='start':p.add_argument('--expect')
        if cmd=='recover':p.add_argument('workspace_id')
        if cmd=='mark': p.add_argument('phase',choices=['working','waiting','checking','review','accepted','cancelled'])
        if cmd=='clean': p.add_argument('--apply',action='store_true')
    a=parser.parse_args()
    require(not any(os.getenv(k) for k in ('GIT_DIR','GIT_WORK_TREE','GIT_INDEX_FILE','GIT_COMMON_DIR','GIT_OBJECT_DIRECTORY')),'请移除 Git 环境覆盖')
    safe(STATE).mkdir(mode=0o700,parents=True,exist_ok=True)
    with (STATE/'.lock').open('a') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX)
        if a.cmd=='list': return {'disk':disk(),'tasks':tasks()}
        if a.cmd in ('plan','start'):
            t=plan(a.name,a.repos)
            if a.cmd=='start' and a.expect:
                require(a.expect.split(',')==[r['start'] for r in t['repos'].values()],'基线已变更，请重新预览')
            if a.backend=='orca':
                native.select(t,ROOT)
            if a.cmd=='start':create(t)
            return {'disk':disk(),'task':t}
        t=load(a.name)
        if a.cmd=='show':return t
        if a.cmd=='recover':
            require('orca' in t and t['status'] in ('creating','unconfirmed'),'仅恢复未完成的原生创建')
            w=native.cli('worktree','show','--worktree','id:'+a.workspace_id)['worktree']
            attach(t,w)
            return t
        if 'orca' in t and t['status']=='cleaning' and a.cmd=='clean' and a.apply and not os.path.lexists(t['directory']):
            native.finish_removal(t,ROOT,git)
            for r in t['repos'].values():r['removed']=True
            t['status']='closed'
            save(t)
            return t
        if 'orca' in t and t['status'] in ('creating','unconfirmed'):
            raise ValueError('创建异常，先按分支和成员核对 Orca，再 recover')
        if 'orca' in t and t['status']!='closed' and a.cmd!='clean':
            native.validate(t,ROOT)
        require(t['status']!='closed','任务已回收')
        if a.cmd=='verify':return verify(t)
        if a.cmd=='clean':return clean(t,a.apply)
        require(t['status'] not in ('cleaning','accepted','cancelled'),'任务已经结束')
        require(t['status']!='creating' or a.phase=='cancelled','创建异常，先核对并取消')
        if a.phase in ('review','accepted'):
            result=verify(t)
            report=safe(STATE/(a.name+'.md'))
            require(report.is_file() and report.stat().st_size>0,'缺少验收报告')
            if a.phase=='review':
                for key,r in t['repos'].items():
                    dst=paths(t['id'],key,t)[1]
                    require(not git(dst,'diff','--name-only') and not git(dst,'ls-files','--others','--exclude-standard'),'请先审查并暂存本任务改动')
                    r['reviewTree']=git(dst,'write-tree')
            if a.phase=='accepted':
                require(t['status']=='review' and all(not x['status'] for x in result.values()),'需先进入待验收且工作树干净')
                for key,r in t['repos'].items():
                    require(git(paths(t['id'],key,t)[1],'rev-parse','HEAD^{tree}')==r['reviewTree'],'代码与初验时不同，请重新验证')
                for key,r in t['repos'].items():r['acceptedHead']=result[key]['head']
        t['status']=a.phase
        save(t)
        return t

if __name__=='__main__':
    try:print(json.dumps(main(),ensure_ascii=False,indent=2))
    except (OSError,ValueError,subprocess.SubprocessError) as ex:
        sys.exit(f'停止，保留现状。{ex}')
