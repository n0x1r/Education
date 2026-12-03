"""Integration checks for the new endpoints and existing learner data."""
import json
from pathlib import Path
import tempfile
import threading
import unittest
import urllib.request
import urllib.error
from rooted.app import create_server
from rooted.curriculum import LESSONS

class PremiumHttpTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.server=create_server(port=0,data_dir=self.tmp.name)
        self.thread=threading.Thread(target=self.server.serve_forever,daemon=True);self.thread.start()
        self.base=f'http://127.0.0.1:{self.server.server_port}'
    def tearDown(self):
        self.server.shutdown();self.server.server_close();self.thread.join();self.tmp.cleanup()
    def get(self,path):
        with urllib.request.urlopen(self.base+'/api/'+path) as response:return json.load(response)
    def post(self,path,body,headers=True):
        request=urllib.request.Request(self.base+'/api/'+path,data=json.dumps(body).encode(),headers={'Content-Type':'application/json',**({'X-Rooted-Client':'1'} if headers else {})})
        with urllib.request.urlopen(request) as response:return json.load(response)
    def test_recall_routes_settings_and_filter(self):
        data=self.get('review');self.assertEqual(data['counts']['total'],112)
        card=data['queue'][0]
        result=self.post('review',dict(action='grade',card_id=card['id'],rating='again'))
        self.assertEqual(result['today']['unique_cards'],1)
        self.assertEqual(result['result']['interval_minutes'],10)
        result=self.post('review',dict(action='settings',daily_goal=10,timezone='UTC'))
        self.assertEqual(result['settings'],dict(daily_goal=10,timezone='UTC'))
        filtered=self.get('review?module=networking');self.assertTrue(all(c['module']=='networking' for c in filtered['queue']))
        with self.assertRaises(urllib.error.HTTPError) as caught:self.get('review?module=unknown')
        self.assertEqual(caught.exception.code,400)
    def test_labs_earn_real_activity_once_and_reset_is_independent(self):
        self.assertEqual(len(self.get('labs')['missions']),9)
        for cmd in ('mkdir fieldnotes','cd case','pwd > ../fieldnotes/location.txt'):
            self.post('labs',dict(action='command',mission_id='wayfinding',command=cmd))
        first=self.post('labs',dict(action='check',mission_id='wayfinding'))
        self.assertTrue(first['state']['passed'])
        self.post('labs',dict(action='check',mission_id='wayfinding'))
        self.assertEqual(self.get('review')['today']['lab_completions'],1)
        self.post('labs',dict(action='reset',mission_id='wayfinding'))
        self.assertEqual(self.get('review')['today']['lab_completions'],1)
    def test_upgrade_retains_notes_quizzes_and_export(self):
        lid=LESSONS[0]['id']
        with self.server.store.edit(lid) as old:
            old['notes']='My existing work';old['bookmark']=True;old['quiz_pass']=True
        self.get('review');self.get('labs')
        state=self.get('lesson/'+lid)
        self.assertEqual(state['notes'],'My existing work');self.assertTrue(state['quiz_pass']);self.assertTrue(state['bookmark'])
        exported=self.get('export')
        self.assertEqual(exported['progress'][lid]['notes'],'My existing work')
        self.assertIn('study',exported);self.assertIn('lab_studio',exported)
        self.assertEqual(exported['study']['streak']['current'],0)
    def test_new_endpoints_reject_form_style_writes(self):
        for path,body in [('review',dict(action='settings',daily_goal=15)),('labs',dict(action='reset',mission_id='playground'))]:
            with self.assertRaises(urllib.error.HTTPError) as caught:self.post(path,body,headers=False)
            self.assertEqual(caught.exception.code,403)

if __name__=='__main__':unittest.main()
