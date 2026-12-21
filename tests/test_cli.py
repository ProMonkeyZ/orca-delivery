import json,os,subprocess,sys,tempfile,unittest
from pathlib import Path

class Standalone(unittest.TestCase):
    def test_git_without_orca(self):
        with tempfile.TemporaryDirectory() as temp:
            home=Path(temp).resolve()
            env=dict(os.environ, HOME=str(home),ORCA_CLI_COMMAND='/missing/orca')
            cli=Path(__file__).resolve().parents[1]/'bin/drama'
            config=home/'.config/drama-delivery/root'
            config.parent.mkdir(parents=True)
            config.write_text(str(home/'projects'))
            repo=home/'projects/clients/sample'
            repo.mkdir(parents=True)
            def run(*args,fail=False):
                result=subprocess.run([sys.executable,str(cli),*args],env=env,capture_output=True,text=True)
                if fail:
                    self.assertNotEqual(result.returncode,0)
                    return
                self.assertEqual(result.returncode,0,result.stderr)
                return json.loads(result.stdout) if result.stdout else None
            def git(*args):
                subprocess.run(['git','-C',repo,*args],check=True,env=env)
            git('init','-q','-b','main')
            git('-c','user.name=test','-c','user.email=test@example.invalid','commit','-qm','base','--allow-empty')
            spec='clients/sample=refs/heads/main'
            self.assertEqual(run('repos'),['clients/sample'])
            run('start','test',spec,'--expect','old',fail=True)
            self.assertEqual(run('dashboard')['tasks'],[])
            t=run('start','test',spec)['task']
            self.assertNotIn('orca',t)
            self.assertEqual(run('status','test')['directory'],t['directory'])
            run('check','test','clients/sample','smoke',sys.executable,'-c','pass')
            self.assertEqual(run('dashboard')['tasks'][0]['last']['exit'],0)
            run('mark','test','cancelled')
            run('clean','test','--apply')
            self.assertEqual(run('dashboard')['tasks'][0]['status'],'closed')
