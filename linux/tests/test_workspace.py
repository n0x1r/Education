"""Appearance settings and the new workspace HTTP boundaries."""
import json
from pathlib import Path
import tempfile
import threading
import unittest
import urllib.request
import urllib.error
from rooted.storage import Store
from rooted.workspace import preferences,set_preferences
from rooted.app import create_server
from rooted.curriculum import LESSONS

class WorkspaceTests(unittest.TestCase):
    def setUp(self):self.tmp=tempfile.TemporaryDirectory();self.store=Store(Path(self.tmp.name)/'progress.sqlite3')
    def tearDown(self):self.tmp.cleanup()
    def test_persistent_appearance_and_old_data(self):
        lid=LESSONS[0]['id']
        with self.store.edit(lid) as state:state['notes']='Keep my observations'
        self.assertEqual(preferences(self.store),dict(theme='dark',text_size=16))
        set_preferences(self.store,dict(theme='light',text_size=20))
        reopened=Store(self.store.path)
        self.assertEqual(preferences(reopened),dict(theme='light',text_size=20))
        self.assertEqual(reopened.get(lid)['notes'],'Keep my observations')
    def test_invalid_settings_do_not_change_saved_values(self):
        for body in ({'theme':'bright'},{'text_size':True},{'text_size':200},{'theme':[]},None):
            with self.assertRaises(ValueError):set_preferences(self.store,body)
        self.assertEqual(preferences(self.store),dict(theme='dark',text_size=16))

class WorkspaceHttpTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.server=create_server(port=0,data_dir=self.tmp.name)
        self.worker=threading.Thread(target=self.server.serve_forever,daemon=True);self.worker.start()
        self.base=f'http://127.0.0.1:{self.server.server_port}'
    def tearDown(self):self.server.shutdown();self.server.server_close();self.worker.join();self.tmp.cleanup()
    def get(self,name):
        with urllib.request.urlopen(self.base+'/api/'+name) as r:return json.load(r)
    def post(self,name,body,custom=True):
        headers={'Content-Type':'application/json'}
        if custom:headers['X-Rooted-Client']='1'
        req=urllib.request.Request(self.base+'/api/'+name,data=json.dumps(body).encode(),headers=headers)
        with urllib.request.urlopen(req) as r:return json.load(r)
    def test_new_routes_and_export(self):
        self.assertEqual(self.get('preferences')['theme'],'dark')
        self.assertEqual(self.post('preferences',{'theme':'light'})['theme'],'light')
        self.assertEqual(len(self.get('studios')['studios']),3)
        response=self.post('assistant',{'action':'ask','message':'Explain TCP vs UDP'})
        self.assertTrue(response['reply']['sources'])
        self.assertEqual(len(self.get('assistant')['history']),2)
        exported=self.get('export')
        self.assertEqual(exported['preferences']['theme'],'light')
        self.assertEqual(len(exported['assistant']['history']),2)
    def test_preview_health_checks_support_head(self):
        req=urllib.request.Request(self.base+'/',method='HEAD')
        with urllib.request.urlopen(req) as response:
            self.assertEqual(response.status,200)
            self.assertEqual(response.read(),b'')
            self.assertGreater(int(response.headers['Content-Length']),0)
    def test_new_write_routes_keep_same_origin_checks(self):
        for path,body in [('preferences',{'theme':'light'}),('assistant',{'action':'clear'}),('studios',{'studio':'network'})]:
            with self.assertRaises(urllib.error.HTTPError) as caught:self.post(path,body,custom=False)
            self.assertEqual(caught.exception.code,403)

if __name__=='__main__':unittest.main()
