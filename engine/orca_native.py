"""Orca local Task Folders. Pin the private create schema; never mutate Orca's DB."""
import json, os, socket, stat, subprocess, uuid
from pathlib import Path

CLI=os.environ.get('ORCA_CLI_COMMAND') or '/Applications/Orca.app/Contents/Resources/bin/orca'
PROFILE=Path.home()/'Library/Application Support/Orca/orca-runtime.json'
SUPPORTED={'1.4.316'}

def need(ok,reason):
    if not ok:
        raise ValueError(reason)

def result(data):
    if not data.get('ok'):
        raise ValueError(data.get('error',{}).get('message','Orca 请求失败'))
    return data['result']

def cli(*args):
    out=subprocess.run([CLI,*args,'--json'],capture_output=True,text=True,timeout=180)
    need(out.stdout,'Orca CLI 未返回结果，检查本机连接')
    return result(json.loads(out.stdout))

def compatible():
    version=subprocess.check_output([CLI,'--version'],text=True,timeout=10).strip()
    need(version in SUPPORTED,'尚未验证此 Orca 版本的成员选择协议，停止原生操作')
    need(not os.getenv('ORCA_ENVIRONMENT') and not os.getenv('ORCA_PAIRING_CODE'),'仅支持本机 Orca')

def select(t,root):
    compatible()
    projects=cli('project','list')['projects']
    matches=[(p,m) for p in projects for m in p['members']
             if m.get('sourcePath')==str(root) and m['kind']=='folder' and m.get('repoId')]
    need(len(matches)==1,'无法唯一识别 Orca 父目录项目')
    p,anchor=matches[0]
    for repo,r in t['repos'].items():
        members=[m for m in p['members'] if m['kind']=='git' and m.get('sourcePath')==str(root/repo)
                 and m.get('sourceHostId','local')=='local']
        need(len(members)==1,'Orca 成员缺失或重复 '+repo)
        r['memberId']=members[0]['id']
    t['orca']={'projectId':p['id'],'repoId':anchor['repoId']}
    t['directory']=None

def request(t):
    # CLI lacks member selection. Use only the current user's local Unix endpoint.
    compatible()
    info=PROFILE.lstat()
    need(stat.S_ISREG(info.st_mode) and info.st_uid==os.getuid(),'Orca 本机配置来源异常')
    cfg=json.loads(PROFILE.read_text())
    endpoint=next((x['endpoint'] for x in cfg['transports'] if x['kind']=='unix'),None)
    need(endpoint and stat.S_ISSOCK(os.stat(endpoint).st_mode) and os.stat(endpoint).st_uid==os.getuid(),
         '缺少本机 Orca socket')
    bases={r['memberId']:r['start'] for r in t['repos'].values()}
    need(len(bases)==len(t['repos'])>0,'成员重复或为空')
    params=dict(repo='id:'+t['orca']['repoId'],name=t['id'],displayName=t['id'],
                branchNameOverride=t['branch'],selectedGitMemberIds=list(bases),
                memberBaseBranches=bases,runHooks=False,activate=False,
                refreshLocalBaseRefOnWorktreeCreate=False)
    with socket.socket(socket.AF_UNIX) as s:
        s.settimeout(240)
        s.connect(endpoint)
        msg=dict(id=str(uuid.uuid4()),authToken=cfg['authToken'],method='worktree.create',params=params)
        s.sendall((json.dumps(msg)+'\n').encode())
        with s.makefile() as stream:
            return result(json.loads(stream.readline()))['worktree']

def bind(t,w,root):
    o=t['orca']
    need(w.get('hostId')=='local' and w.get('projectId')==o['projectId'] and w.get('repoId')==o['repoId']
         and not w.get('isMainWorktree') and w.get('taskFolderId') and w.get('instanceId'),'非目标本机任务')
    folder=Path(w['taskFolderRoot'])
    need(folder.is_absolute() and folder.resolve()==folder and folder.is_dir()
         and not root.is_relative_to(folder),'任务目录异常')
    identity=dict(id=w['id'],instanceId=w['instanceId'],taskFolderId=w['taskFolderId'])
    if 'id' in o:
        need(all(o[k]==v for k,v in identity.items()) and t['directory']==str(folder),'Orca 工作区身份已变更')
    members=w['taskFolderMembers']
    need(len(members)==len(t['repos']),'Orca 检出仓库数量不符')
    for repo,r in t['repos'].items():
        match=[m for m in members if m['memberId']==r['memberId']]
        need(len(match)==1,'成员身份不匹配')
        m=match[0]
        need(m['kind']=='git' and m['sourcePath']==str(root/repo) and m['branch']==t['branch']
             and m['checkoutPath']==str(folder/repo) and (folder/repo).resolve()==folder/repo,
             'Orca 检出路径或分支不符合预期 '+repo)
    o.update(identity)
    t['directory']=str(folder)

def validate(t,root):
    compatible()
    w=cli('worktree','show','--worktree','id:'+t['orca']['id'])['worktree']
    bind(t,w,root)
    folder=Path(t['directory'])
    manifest=folder/'.orca-task-folder.json'
    need(manifest.is_file() and not manifest.is_symlink(),'缺少 Orca 清单')
    meta=json.loads(manifest.read_text())
    need(meta['id']==w['taskFolderId'] and meta['taskRootPath']==str(folder)
         and meta['projectId']==w['projectId'] and meta['branchName']==t['branch']
         and meta['members']==w['taskFolderMembers'],'Orca 清单与运行状态不一致')
    return meta

def check_extras(t,root,meta):
    folder=Path(t['directory'])
    allowed=set(meta.get('linkedRootEntries',[]))
    for parent,dirs,files in os.walk(folder,onerror=raise_error):
        for item in dirs[:]+files:
            p=Path(parent)/item
            rel=str(p.relative_to(folder))
            if p.is_symlink():
                need(rel in allowed and os.path.abspath(p.parent/os.readlink(p))==str(root/rel),
                     '任务目录有未知链接 '+rel)
                if item in dirs: dirs.remove(item)
            elif rel in t['repos']:
                dirs.remove(item)
            elif item not in dirs:
                need(rel=='.orca-task-folder.json','任务目录有额外文件 '+rel)

def raise_error(error):
    raise error

def remove(t,root,git):
    check_extras(t,root,validate(t,root))
    need(not Path.cwd().resolve().is_relative_to(Path(t['directory'])),'请从任务目录外回收')
    # Orca may delete member branches. Keep reachable until each ref is confirmed.
    ref='refs/heads/'+t['branch']
    hold='refs/drama-delivery/'+t['orca']['instanceId']
    for repo,r in t['repos'].items():
        sha=git(root/repo,'rev-parse',ref)
        need(sha==(r['start'] if t['outcome']=='cancelled' else r['acceptedHead']),'分支发生变化')
        old=git(root/repo,'for-each-ref','--format=%(objectname)',hold)
        need(not old or old==sha,'保护引用冲突')
        git(root/repo,'update-ref',hold,sha,old or '0'*len(sha))
    reply=cli('worktree','rm','--worktree','id:'+t['orca']['id'])
    need(reply.get('removed') and not Path(t['directory']).exists(),'Orca 未完成回收，请复核')
    finish_removal(t,root,git)

def finish_removal(t,root,git):
    compatible()
    need(t['status']=='cleaning' and not os.path.lexists(t['directory']),'回收尚未完成')
    catalog=cli('worktree','list')
    need(not catalog.get('truncated') and all(w['id']!=t['orca']['id'] for w in catalog['worktrees']),
         'Orca 仍登记该任务或列表不完整')
    ref='refs/heads/'+t['branch']
    hold='refs/drama-delivery/'+t['orca']['instanceId']
    for repo,r in t['repos'].items():
        sha=r['start'] if t['outcome']=='cancelled' else r['acceptedHead']
        src=root/repo
        held=git(src,'for-each-ref','--format=%(objectname)',hold)
        need(not held or held==sha,'保护引用与预期不符')
        if not git(src,'branch','--list',t['branch']):
            need(held==sha,'缺少保护引用，请人工核对')
            git(src,'update-ref',ref,sha,'0'*len(sha))
        need(git(src,'rev-parse',ref)==sha,'分支需人工核对，已保留保护引用')
        if held:git(src,'update-ref','-d',hold,sha)
        need('worktree '+str(Path(t['directory'])/repo) not in git(src,'worktree','list','--porcelain').splitlines(),
             'Git 仍登记工作树')
