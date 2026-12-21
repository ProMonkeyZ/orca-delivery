"""Run a task-local check with disposable build scratch space. No shell evaluation."""
import datetime, json, os, subprocess, sys, tempfile, time
from pathlib import Path
import delivery as d

def run(name, repo, label, argv):
    d.require(d.SLUG.fullmatch(label) and argv,'用短英文标签标识检查，必须提供命令')
    d.require(not any(os.getenv(k) for k in ('GIT_DIR','GIT_WORK_TREE','GIT_INDEX_FILE','GIT_COMMON_DIR','GIT_OBJECT_DIRECTORY')),'请移除 Git 环境覆盖')
    task=d.load(name)
    d.require(task['status'] in ('working','checking'),'只接受正在开发或检查的任务')
    _,path=d.inspect(task,repo)
    stamp=datetime.datetime.now().astimezone().isoformat(timespec='seconds')
    start=time.monotonic()
    code=125
    head=d.git(path,'rev-parse','HEAD')
    try:
        with tempfile.TemporaryDirectory(prefix='drama-'+name+'-') as folder:
            scratch=str(Path(folder).resolve())
            args=[arg.replace('{scratch}',scratch) for arg in argv]
            result=subprocess.run(args,cwd=path,env=dict(os.environ,DRAMA_SCRATCH=scratch))
            code=result.returncode
    finally:
        record=dict(time=stamp,repo=repo,head=head,label=label,exit=code,seconds=round(time.monotonic()-start,2))
        with d.safe(d.STATE/(name+'.checks.jsonl')).open('a') as f:
            f.write(json.dumps(record)+'\n')
    return code

if __name__=='__main__':
    if len(sys.argv)<5:sys.exit('check.py TASK REPO LABEL PROGRAM [ARGS...]')
    sys.exit(run(*sys.argv[1:4],sys.argv[4:]))
