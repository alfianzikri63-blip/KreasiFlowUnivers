import os, tempfile, unittest, json, base64, zipfile, io
from pathlib import Path
from unittest.mock import patch
import server as s
class Tests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.old=s.DATA;s.DATA=Path(self.tmp.name)
    def tearDown(self):s.DATA=self.old;self.tmp.cleanup()
    def test_pack_contract(self):
        j=s.create('test');j.update(script=' '.join(['roda']*30),facts='test');o={'beats':json.loads((s.SKILL/'beats.json').read_text()),'model':(s.SKILL/'model.js').read_text(),'state':(s.SKILL/'state.js').read_text()};p=s.pack(j,o);self.assertLessEqual(len(p),60000);self.assertIn('assets/episode/model.js',zipfile.ZipFile(io.BytesIO(base64.b64decode(p))).namelist())
    def test_invalid_overlay(self):
        with self.assertRaises(ValueError):s.pack(s.create(),{'beats':{},'model':'bad','state':'bad'})
    def test_script_and_resume(self):
        j=s.create();out={'title':'Roda gigi','script':' '.join(['roda']*30),'facts':'Perlu verifikasi'}
        with patch.object(s,'gemini',return_value=out):s.work(j['id'],'script')
        self.assertEqual(s.load(j['id'])['stage'],'script_ready')
        with patch.object(s,'gemini',side_effect=RuntimeError('test error')):s.work(j['id'],'episode')
        self.assertEqual(s.load(j['id'])['stage'],'script_ready');self.assertEqual(s.load(j['id'])['error'],'test error')
    def test_dispatch(self):
        j=s.create();j.update(stage='episode_ready',episode_b64='abc');s.save(j)
        with patch.object(s,'gh',return_value={}) as call:s.dispatch(j)
        self.assertEqual(s.load(j['id'])['stage'],'submitted');self.assertEqual(call.call_args.args[1]['inputs']['job_id'],j['id'])
    def test_sync(self):
        j=s.create();j['stage']='submitted';s.save(j)
        with patch.object(s,'gh',side_effect=[{'workflow_runs':[{'display_title':'KFU '+j['id'],'id':7}]},{'status':'completed','conclusion':'success','html_url':'https://github.com/test'},{'artifacts':[{'name':'kfu-'+j['id'],'id':9,'expired':False}]}]):s.sync(j)
        self.assertEqual(s.load(j['id'])['stage'],'completed');self.assertEqual(s.load(j['id'])['artifact_id'],9)
    def test_failed_dispatch_no_auto_retry(self):
        j=s.create();j.update(stage='episode_ready',episode_b64='abc');s.save(j)
        with patch.object(s,'gh',side_effect=RuntimeError('network')):s.work(j['id'],'render')
        self.assertEqual(s.load(j['id'])['stage'],'dispatching')
        with self.assertRaises(ValueError):s.start(j['id'],'auto')
if __name__=='__main__':unittest.main()
