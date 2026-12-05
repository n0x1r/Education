"""Verify Android WebView JavaScript adapters using a mocked native interface.

Run: python3 tests/browser_android_check.py (Playwright + Chromium required).
This is a browser contract test, not an Android device/emulator runtime test.
Temporary learner data and mock bridge calls never touch platform storage.
"""
import base64
from datetime import datetime, timedelta, timezone
import io
import json
from pathlib import Path
import shutil
import sys
import tempfile
import threading
import urllib.request
from unittest.mock import patch
import zipfile

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from playwright.sync_api import expect, sync_playwright
from rooted.app import create_server
from rooted.curriculum import LESSONS


NATIVE_MOCK = r'''(() => {
  const calls = window.__rootedNativeCalls = {files: [], copies: [], prints: 0,
      browserBlobFallbacks: 0, browserPrintFallbacks: 0, browserClipboardFallbacks: 0};
  window.RootedAndroid = {
    saveFile(name, mime, encoded) { calls.files.push({name, mime, encoded}); },
    copyText(text) { calls.copies.push(text); },
    printPage() { calls.prints += 1; }
  };
  const originalCreate = URL.createObjectURL.bind(URL);
  URL.createObjectURL = function(blob) { calls.browserBlobFallbacks += 1; return originalCreate(blob); };
  window.print = function() { calls.browserPrintFallbacks += 1; };
  Object.defineProperty(navigator, 'clipboard', {configurable: true, value: {
    writeText: async function(text) { calls.browserClipboardFallbacks += 1; }
  }});
})();'''


def run_checks():
    with tempfile.TemporaryDirectory() as directory, patch.dict('os.environ',{'ROOTED_OLLAMA_MODEL':''}):
        server=create_server(port=0,data_dir=directory)
        worker=threading.Thread(target=server.serve_forever,daemon=True);worker.start()
        base=f'http://127.0.0.1:{server.server_port}'
        def get_api(name):
            with urllib.request.urlopen(base+'/api/'+name) as response:return json.load(response)
        try:
            with sync_playwright() as p:
                browser=p.chromium.launch(headless=True,executable_path=shutil.which('chromium'))
                page=browser.new_page(viewport={'width':430,'height':900})
                page.add_init_script(NATIVE_MOCK)
                errors=[];downloads=[]
                page.on('pageerror',lambda error:errors.append(str(error)))
                page.on('download',lambda item:downloads.append(item.suggested_filename))
                def go(route,heading):
                    page.goto(base+'/#/'+route)
                    page.get_by_role('heading',name=heading,exact=True).wait_for()
                def calls():return page.evaluate('() => window.__rootedNativeCalls')

                lesson=LESSONS[0]
                note='Android observations — λ, quotes "ok", and <practice>.'
                with server.store.edit(lesson['id']) as state:state['notes']=note
                go('progress','Look how far you’re growing.')
                before=len(calls()['files'])
                page.get_by_role('button',name='Export my progress',exact=True).click()
                page.wait_for_function('(count) => window.__rootedNativeCalls.files.length === count + 1',arg=before)
                exported=calls()['files'][-1]
                assert exported['name']=='rooted-progress.json'
                assert exported['mime']=='application/json'
                payload=base64.b64decode(exported['encoded'],validate=True)
                report=json.loads(payload.decode('utf-8'))
                assert report['format']=='rooted-progress-v1'
                assert report['progress'][lesson['id']]['notes']==note
                assert report['progress'][lesson['id']]['completed'] is False
                expect(page.locator('#toast')).to_have_text('Choose where to save your file.')
                assert calls()['browserBlobFallbacks']==0

                go('labs','From “I get it” to “I can do it.”')
                before=len(calls()['files'])
                page.get_by_role('link',name='Download VM practice pack',exact=True).click()
                page.wait_for_function('(count) => window.__rootedNativeCalls.files.length === count + 1',arg=before)
                exported=calls()['files'][-1]
                assert exported['name']=='rooted-linux-practice.zip'
                assert exported['mime']=='application/zip'
                archive=base64.b64decode(exported['encoded'],validate=True)
                with zipfile.ZipFile(io.BytesIO(archive)) as packed:
                    assert packed.testzip() is None
                    assert 'rooted-practice/analyze.py' in packed.namelist()
                    assert len([name for name in packed.namelist() if '/worksheets/' in name])==8
                    assert not any('sqlite3' in name for name in packed.namelist())
                assert calls()['browserBlobFallbacks']==0
                assert downloads==[],downloads
                assert page.url.endswith('#/labs'),'The native download unexpectedly navigated the WebView'

                go('reference/commands?q=sha256sum','A little help at the prompt.')
                expect(page.locator('.reference-card')).to_have_count(1)
                command=page.locator('.reference-card pre').inner_text()
                before=len(calls()['copies'])
                page.get_by_role('button',name='Copy example',exact=True).click()
                page.wait_for_function('(count) => window.__rootedNativeCalls.copies.length === count + 1',arg=before)
                assert calls()['copies'][-1]==command
                assert calls()['browserClipboardFallbacks']==0

                # Seed an earned fixture to expose the certificate print control.
                for item in LESSONS:
                    with server.store.edit(item['id']) as state:
                        state['read']=state['quiz_pass']=state['completed']=True
                        state['lab']['done']=list(range(len(item['tasks'])))
                        state['best_score']=len(item['questions'])
                go('progress','Look how far you’re growing.')
                expect(page.locator('#certificate')).to_be_visible()
                before=calls()['prints']
                page.get_by_role('button',name='Print completion certificate',exact=True).click()
                page.wait_for_function('(count) => window.__rootedNativeCalls.prints === count + 1',arg=before)
                assert calls()['browserPrintFallbacks']==0

                # Oversized payloads must reject before encoding or falling back to a blob URL.
                before=calls()
                rejected=page.evaluate('''async () => {
                  try { await saveRootedDownload(new Blob([new Uint8Array(20*1024*1024+1)]), 'too-large.bin');
                    return {rejected:false};
                  } catch(error) { return {rejected:true,message:error.message}; }
                }''')
                assert rejected['rejected'] and 'too large' in rejected['message']
                assert len(calls()['files'])==len(before['files'])
                assert calls()['browserBlobFallbacks']==before['browserBlobFallbacks']==0
                assert downloads==[]

                # Pause page timers before typing: only rooted:background can flush this draft.
                go('lesson/'+lesson['id']+'/learn',lesson['title'])
                instant=datetime(2026,1,1,12,0,tzinfo=timezone.utc)
                page.clock.install(time=instant)
                page.clock.pause_at(instant+timedelta(seconds=1))
                draft='Background flush saved before the autosave timer could run.'
                page.get_by_label('Lesson notes',exact=True).fill(draft)
                assert get_api('progress')[lesson['id']]['notes']==note
                with page.expect_response(lambda response:response.url==base+'/api/lesson/'+lesson['id'] and response.request.method=='POST' and response.request.post_data_json.get('action')=='note') as response:
                    page.evaluate('() => window.dispatchEvent(new Event("rooted:background"))')
                assert response.value.ok,response.value.text()
                assert get_api('progress')[lesson['id']]['notes']==draft
                assert calls()['browserBlobFallbacks']==0
                assert not errors,errors
                browser.close()
            print('Android browser contract passed: native JSON/ZIP saves, clipboard, certificate printing, 20MB rejection without blob fallback, and background note flush with paused timers. No Android device runtime was exercised.')
        finally:
            server.shutdown();server.server_close();worker.join()


if __name__=='__main__':run_checks()
