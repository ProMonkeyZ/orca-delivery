import check,json,sys,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
import delivery as d

class Delivery(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root=Path(tmp.name).resolve()
        cfg=patch.multiple(d,ROOT=root,STATE=root/'state',WORK=root/'.worktrees/delivery',
                           disk=lambda:{'parallel':3})
        cfg.start()
        self.addCleanup(cfg.stop)
        self.repos=['clients/example','backend/demo']
        for repo in self.repos:
            p=root/repo
            p.mkdir(parents=True)
            d.git(p,'init','-q','-b','main')
            d.git(p,'config','user.name','Test')
            d.git(p,'config','user.email','test@example.invalid')
            d.git(p,'config','commit.gpgsign','false')
            d.git(p,'config','core.hooksPath','/dev/null')
            (p/'.gitignore').write_text('ignored\n')
            d.git(p,'add','.gitignore')
            d.git(p,'commit','-qm','base')
        self.specs=[r+'=refs/heads/main' for r in self.repos]
        self.call('start','a',*self.specs)

    def call(self,*args):
        if args[0] in ('start','plan'):args=(*args,'--backend','git')
        with patch.object(sys,'argv',['delivery',*args]):
            return d.main()

    def test_parallel(self):
        self.call('start','b',*self.specs)
        for name in ['a','b']:self.call('mark',name,'cancelled')
        path=d.WORK/'a'/self.repos[1]/'ignored'
        path.write_text('keep')
        with self.assertRaises(ValueError):self.call('clean','a','--apply')
        self.assertTrue((d.WORK/'a'/self.repos[0]).exists())
        self.call('clean','b','--apply')
        self.assertEqual(path.read_text(),'keep')
        path.unlink()
        self.call('clean','a','--apply')
        self.assertFalse((d.WORK/'a').exists())

    def test_accept(self):
        p=d.WORK/'a'/self.repos[0]
        (d.STATE/'a.md').write_text('test report')
        (p/'file').write_text('feature')
        with self.assertRaises(ValueError): self.call('mark','a','review')
        d.git(p,'add','file')
        self.call('mark','a','review')
        d.git(p,'commit','-qm','feature')
        (p/'file').write_text('new')
        d.git(p,'commit','-qam','after review')
        with self.assertRaises(ValueError): self.call('mark','a','accepted')
        self.call('verify','a')
        self.call('mark','a','review')
        self.call('mark','a','accepted')
        with self.assertRaises(d.subprocess.CalledProcessError):self.call('clean','a','--apply')
        d.git(d.ROOT/self.repos[0],'merge','--ff-only','delivery/a')
        self.assertTrue(self.call('clean','a')['preview'])
        self.assertTrue(p.exists())
        self.call('clean','a','--apply')
        self.assertTrue((d.STATE/'a.md').exists())
        self.assertFalse(p.exists())

    def test_check(self):
        for code in (0,3):
            self.assertEqual(check.run('a',self.repos[0],'unit',[sys.executable,'-c',
                'import pathlib,sys;pathlib.Path("seen").write_text(sys.argv[1]);sys.exit(int(sys.argv[2]))',
                '{scratch}',str(code)]),code)
            self.assertFalse(Path((d.WORK/'a'/self.repos[0]/'seen').read_text()).exists())
        results=[json.loads(line)['exit'] for line in (d.STATE/'a.checks.jsonl').read_text().splitlines()]
        self.assertEqual(results,[0,3])

    def test_boundaries(self):
        for n in ['../outside','a']:
            with self.assertRaises(ValueError):self.call('start',n,*self.specs)
        with self.assertRaises(ValueError):self.call('start','bad','frontend/../x=refs/heads/main')
        with patch.object(d,'disk',return_value={'parallel':0}):
            with self.assertRaises(ValueError):self.call('start','b',*self.specs)
        self.call('mark','a','cancelled')
        p=d.WORK/'a'/self.repos[0]
        d.git(p,'switch','-qc','other')
        with self.assertRaises(ValueError):self.call('clean','a','--apply')
        self.assertTrue(p.exists())

if __name__=='__main__':unittest.main()
