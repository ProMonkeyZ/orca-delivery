import os,tempfile,unittest,json
from pathlib import Path
from unittest.mock import patch
import delivery as d
import orca_native as native
import test_delivery

class Native(unittest.TestCase):
    setUp=test_delivery.Delivery.setUp
    call=test_delivery.Delivery.call

    def test_select_and_recover(self):
        t=d.plan('b',self.specs)
        members=[dict(kind='folder',repoId='anchor',sourcePath=str(d.ROOT))]
        for i,k in enumerate(self.repos):
            members.append(dict(kind='git',id=str(i),sourcePath=str(d.ROOT/k)))
        project=dict(id='p',members=members)
        with patch.object(native,'compatible'),patch.object(native,'cli',return_value={'projects':[project]}):
            native.select(t,d.ROOT)
        with patch.object(native,'request',side_effect=TimeoutError):
            with self.assertRaises(TimeoutError):d.create(t)
        self.assertEqual(d.load('b')['status'],'unconfirmed')
        folder=d.ROOT/'native'
        w=dict(id='w',projectId='p',repoId='anchor',hostId='local',instanceId='i',
               taskFolderId='f',taskFolderRoot=str(folder),taskFolderMembers=[])
        for repo,r in t['repos'].items():
            dst=folder/repo
            dst.parent.mkdir(parents=True)
            d.git(d.ROOT/repo,'worktree','add','-b',t['branch'],str(dst),r['start'])
            w['taskFolderMembers'].append(dict(kind='git',memberId=r['memberId'],branch=t['branch'],
                sourcePath=str(d.ROOT/repo),checkoutPath=str(dst)))
        manifest=dict(id='f',taskRootPath=str(folder),projectId='p',branchName=t['branch'],members=w['taskFolderMembers'])
        (folder/'.orca-task-folder.json').write_text(json.dumps(manifest))
        with patch.object(native,'compatible'),patch.object(native,'cli',return_value={'worktree':w}):
            test_delivery.Delivery.call(self,'recover','b','w')
            t=d.load('b')
            self.assertEqual(t['status'],'working')
            with self.assertRaises(ValueError):native.bind(t,dict(w,instanceId='other'),d.ROOT)
            test_delivery.Delivery.call(self,'mark','b','cancelled')
            (folder/'note').write_text('keep')
            with self.assertRaises(ValueError):test_delivery.Delivery.call(self,'clean','b','--apply')
            self.assertEqual((folder/'note').read_text(),'keep')
            (folder/'note').unlink()
            d.git(d.ROOT/self.repos[1],'worktree','lock',str(folder/self.repos[1]))
            with self.assertRaises(ValueError):test_delivery.Delivery.call(self,'clean','b','--apply')
            self.assertTrue((folder/self.repos[0]).exists())

    def test_restore(self):
        t=d.load('a')
        t.update(orca={'instanceId':'iid','id':'w'},outcome='cancelled',status='cleaning')
        for k,r in t['repos'].items():
            src=d.ROOT/k
            d.git(src,'update-ref','refs/drama-delivery/iid',r['start'])
            d.git(src,'worktree','remove',str(d.WORK/'a'/k))
            d.git(src,'branch','-d',t['branch'])
            (d.WORK/'a'/k).parent.rmdir()
        (d.WORK/'a').rmdir()
        d.save(t)
        with patch.object(native,'compatible'),patch.object(native,'cli',return_value={'worktrees':[]}):
            self.assertEqual(test_delivery.Delivery.call(self,'clean','a','--apply')['status'],'closed')
        for k,r in t['repos'].items():
            self.assertEqual(d.git(d.ROOT/k,'rev-parse',t['branch']),r['start'])
