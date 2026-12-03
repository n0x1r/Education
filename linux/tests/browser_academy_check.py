"""Optional academy UI checks: python3 tests/browser_academy_check.py.

Requires Playwright and system Chromium or installed Playwright Chromium.
All data is synthetic and temporary; no model service or external lab is used.
"""
import json
import os
from pathlib import Path
import re
import shutil
import sys
import tempfile
import threading
import urllib.request
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from playwright.sync_api import expect, sync_playwright
from rooted.app import create_server
from rooted.curriculum import LESSONS


def run_checks():
    artifacts=Path(os.environ.get('ROOTED_SCREENSHOT_DIR','/workspace' if Path('/workspace').is_dir() else str(Path.cwd()/'browser-artifacts')))
    artifacts.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory() as directory, patch.dict(os.environ,{'ROOTED_OLLAMA_MODEL':''}):
        server=create_server(port=0,data_dir=directory)
        worker=threading.Thread(target=server.serve_forever,daemon=True);worker.start()
        base=f'http://127.0.0.1:{server.server_port}'
        def get_api(path):
            with urllib.request.urlopen(base+'/api/'+path) as response:return json.load(response)
        def post_api(path,body):
            request=urllib.request.Request(base+'/api/'+path,data=json.dumps(body).encode(),headers={'Content-Type':'application/json','X-Rooted-Client':'1'})
            with urllib.request.urlopen(request) as response:return json.load(response)
        try:
            with sync_playwright() as p:
                browser=p.chromium.launch(headless=True,executable_path=shutil.which('chromium'))
                page=browser.new_page(viewport={'width':1440,'height':1050},device_scale_factor=1)
                errors=[];page.on('pageerror',lambda error:errors.append(str(error)))
                def go(route,heading=None):
                    page.goto(base+'/#/'+route)
                    if heading:page.get_by_role('heading',name=heading,exact=True).wait_for()
                    else:page.locator('#main h1').wait_for()
                def studio_prediction(value):
                    field=page.locator('#studio-prediction-input')
                    expect(page.locator('#studio-predict-button')).to_be_enabled()
                    if field.evaluate('(el) => el.tagName')=='SELECT':field.select_option(value)
                    else:field.fill(value)
                    with page.expect_response(lambda r:r.url==base+'/api/studios' and r.request.method=='POST' and r.request.post_data_json.get('action')=='predict') as response:
                        page.get_by_role('button',name='Check my prediction & reveal',exact=True).click()
                    result=response.value.json();assert response.value.ok,result
                    expect(page.locator('.studio-feedback')).to_be_visible()
                    return result
                def ask(question):
                    page.get_by_label('Your question',exact=True).fill(question)
                    with page.expect_response(lambda r:r.url==base+'/api/assistant' and r.request.method=='POST' and r.request.post_data_json.get('action')=='ask') as response:
                        page.locator('#coach-form').get_by_role('button',name='Ask Rooted',exact=True).click()
                    result=response.value.json();assert response.value.ok,result
                    expect(page.get_by_label('Your question',exact=True)).to_have_value('')
                    expect(page.locator('.coach-message.assistant').last).to_be_visible()
                    return result

                go('dashboard','Build skills that stay with you.')
                expect(page.locator('body')).to_have_attribute('data-theme','dark')
                expect(page.locator('.academy-studio-card')).to_have_count(3)
                expect(page.locator('.academy-banner')).to_contain_text('Ask a question.')
                assert not re.search(r'\bMIT\b|Massachusetts Institute',page.locator('body').inner_text(),re.I)
                page.screenshot(path=str(artifacts/'rooted-academy-today.png'),full_page=False)
                page.screenshot(path=str(artifacts/'rooted-academy-today-full.png'),full_page=True)
                page.get_by_role('button',name='Use light appearance',exact=True).click()
                expect(page.locator('body')).to_have_attribute('data-theme','light')
                page.reload();page.get_by_role('heading',name='Build skills that stay with you.').wait_for()
                expect(page.locator('body')).to_have_attribute('data-theme','light')
                assert get_api('preferences')['theme']=='light'
                page.get_by_role('button',name='Use dark appearance',exact=True).click()
                expect(page.locator('body')).to_have_attribute('data-theme','dark')
                page.get_by_role('button',name='Reading and appearance settings',exact=True).click()
                page.get_by_label('Reading size',exact=True).select_option('20')
                page.get_by_role('button',name='Save appearance',exact=True).click()
                expect(page.locator('#appearance-dialog')).not_to_be_visible()
                assert get_api('preferences')['text_size']==20
                page.set_viewport_size({'width':390,'height':844})
                assert page.evaluate('() => document.documentElement.scrollWidth <= window.innerWidth'),'Today overflows at large text'
                page.get_by_role('button',name='Reading and appearance settings',exact=True).click()
                page.get_by_label('Reading size',exact=True).select_option('16')
                page.get_by_role('button',name='Save appearance',exact=True).click()
                expect(page.locator('#appearance-dialog')).not_to_be_visible()
                page.set_viewport_size({'width':1440,'height':1050})

                print('Checking workspace navigation…',flush=True)
                page.keyboard.press('Control+k')
                expect(page.get_by_role('dialog')).to_be_visible()
                page.get_by_label('Search the workspace',exact=True).fill('sha256sum')
                result=page.locator('.command-result').filter(has_text='sha256sum').first
                expect(result).to_be_visible();result.click()
                page.get_by_label('Search reference',exact=True).wait_for()
                expect(page.get_by_label('Search reference',exact=True)).to_have_value('sha256sum')
                expect(page.locator('.reference-card h3').first).to_have_text('sha256sum')
                page.keyboard.press('Control+k')
                page.get_by_label('Search the workspace',exact=True).fill('Absolute and relative paths')
                page.locator('.command-result').filter(has_text='Absolute and relative paths').click()
                page.get_by_role('heading',name='Absolute and relative paths',exact=True).wait_for()
                expect(page.locator('a[href="#/assistant?lesson=fundamentals-paths"]')).to_be_visible()
                page.get_by_role('button',name='Focus mode',exact=True).click()
                expect(page.locator('body')).to_have_class(re.compile(r'focus-reading'))
                expect(page.locator('#coach-launch')).not_to_be_visible()
                page.keyboard.press('Escape');expect(page.locator('body')).not_to_have_class(re.compile(r'focus-reading'))

                print('Checking the assistant…',flush=True)
                go('assistant','A little guidance. A deeper understanding.')
                expect(page.locator('.coach-heading')).to_contain_text('Offline course coach')
                expect(page.locator('.coach-prompts button').first).to_be_visible()
                clean=ask('What is the difference between a shell and a terminal?')
                assert clean['reply']['sources']
                page.locator('#coach-feed').evaluate('(el) => el.scrollTop = 0')
                page.screenshot(path=str(artifacts/'rooted-academy-assistant.png'),full_page=False)
                result=ask('Explain a pipeline with an example. <script>window.__rootedUnsafe=true</script>')
                assert result['reply']['provider']=='course-coach'
                assert result['reply']['sources']
                expect(page.locator('.coach-source').first).to_be_visible()
                assert page.evaluate('() => typeof window.__rootedUnsafe')=='undefined'
                assert '<script>' in page.locator('.coach-message.user').last.inner_text()
                saved_history=get_api('assistant')['history']
                page.reload();page.get_by_role('heading',name='A little guidance. A deeper understanding.').wait_for()
                expect(page.locator('.coach-message')).to_have_count(len(saved_history))

                # Coaching uses actual saved mission context but does not execute a command.
                post_api('labs',{'action':'command','mission_id':'streams','command':'cat missing.txt'})
                lesson=LESSONS[0]
                post_api('lesson/'+lesson['id'],{'action':'note','notes':'Preserve this observation.'})
                recall=get_api('review')['queue'][0]
                post_api('review',{'action':'grade','card_id':recall['id'],'rating':'good'})
                before_lab=get_api('labs')['states']['streams'];before_progress=get_api('progress');before_review=get_api('review')['counts']
                go('assistant?mission=streams','A little guidance. A deeper understanding.')
                expect(page.locator('.coach-context')).to_contain_text('streams')
                coached=ask('Why did my last command fail? Give me a nudge without the full solution.')
                assert 'missing.txt' in coached['reply']['text']
                assert 'errors.txt' in coached['reply']['text']
                assert coached['reply']['sources'][0]['href']=='#/labs/streams'
                assert get_api('labs')['states']['streams']==before_lab
                page.get_by_role('button',name='Clear conversation',exact=True).click()
                expect(page.locator('#coach-clear-dialog')).to_be_visible()
                page.locator('#coach-clear-dialog').get_by_role('button',name='Keep conversation',exact=True).click()
                expect(page.locator('.coach-message.assistant').last).to_be_visible()
                page.get_by_role('button',name='Clear conversation',exact=True).click()
                page.locator('#coach-clear-dialog').get_by_role('button',name='Clear conversation',exact=True).click()
                expect(page.locator('.coach-empty')).to_be_visible()
                assert get_api('assistant')['history']==[]
                assert get_api('labs')['states']['streams']==before_lab
                assert get_api('progress')==before_progress
                assert get_api('review')['counts']==before_review

                # Permissions: prediction is required, then real changed bits produce a new mode.
                print('Checking studio predictions…',flush=True)
                go('studios/permissions','See the idea in motion.')
                page.get_by_label('Your predicted mode',exact=True).wait_for()
                expect(page.locator('.studio-mode')).to_have_count(0)
                wrong=studio_prediction('000');assert wrong['prediction']['correct'] is False
                assert wrong['result']['mode']=='640'
                expect(page.locator('.studio-mode strong')).to_have_text('640')
                page.locator('input[name="group-write"]').check()
                expect(page.locator('.studio-mode')).to_have_count(0)
                correct=studio_prediction('660');assert correct['prediction']['correct'] is True
                assert correct['result']['mode']=='660'
                page.get_by_label('What kind of item?',exact=True).select_option('directory')
                result=studio_prediction('660');assert result['result']['symbolic']=='drw-rw----'
                expect(page.locator('.studio-role')).to_contain_text('Directory bits concern names and traversal')
                page.screenshot(path=str(artifacts/'rooted-academy-studio.png'),full_page=False)

                # Pipeline: a stage is inspectable, and sort changes uniq's result.
                go('studios/pipeline','See the idea in motion.')
                page.get_by_label('Your predicted newline count',exact=True).wait_for()
                first=studio_prediction('3');assert first['prediction']['correct'] is True
                assert first['result']['wc_count']==3
                page.get_by_label('Sort records',exact=True).check()
                page.get_by_label('Remove adjacent duplicates (uniq)',exact=True).check()
                page.get_by_label('Count newline characters (wc -l)',exact=True).check()
                final=studio_prediction('2');assert final['prediction']['correct'] is True
                assert final['result']['terminal_output']=='2\n'
                page.locator('[data-studio-stage="2"]').click()
                expect(page.locator('#studio-stage-detail h3').first).to_have_text('Put records in order')
                page.get_by_label('Send the last stage to',exact=True).select_option('file')
                redirected=studio_prediction('2');assert redirected['result']['terminal_output']==''
                assert redirected['result']['virtual_file']['contents']=='2\n'
                expect(page.locator('.studio-role')).to_contain_text('Virtual report.txt contents')

                # Network: a TLS identity failure must not be mistaken for a DNS failure.
                go('studios/network','See the idea in motion.')
                page.get_by_label('Choose a request scenario',exact=True).select_option('tls')
                page.get_by_label('Your predicted layer',exact=True).wait_for()
                result=studio_prediction('tls');assert result['prediction']['correct'] is True
                assert next(step for step in result['result']['steps'] if step['id']=='tls')['status']=='failed'
                page.locator('[data-studio-step="tls"]').click()
                expect(page.locator('.studio-stage-detail')).to_contain_text('hostname does not match')
                page.locator('[data-studio-step="http"]').click()
                expect(page.locator('.studio-stage-detail')).to_contain_text('Why this step is not attempted')

                # Every new view stays usable on a phone, in each palette.
                print('Checking both phone palettes…',flush=True)
                page.set_viewport_size({'width':390,'height':844})
                for theme in ('dark','light'):
                    post_api('preferences',{'theme':theme,'text_size':16})
                    page.reload();page.locator('#main h1').wait_for()
                    for route in ('dashboard','assistant','studios/permissions','studios/pipeline','studios/network','labs/streams'):
                        go(route)
                        expect(page.locator('body')).to_have_attribute('data-theme',theme)
                        assert page.evaluate('() => document.documentElement.scrollWidth <= window.innerWidth'),(theme,route)
                page.screenshot(path=str(artifacts/'rooted-academy-mobile.png'),full_page=True)
                assert not errors,errors
                browser.close()
            print('Academy browser passed: appearance persistence/large text, command menu, grounded assistant/source links/history/context/clear isolation, interactive studio predictions and changed outcomes, focus mode, dark/light phone layouts. Screenshots: rooted-academy-*.png')
        finally:
            server.shutdown();server.server_close();worker.join()


if __name__=='__main__':run_checks()
