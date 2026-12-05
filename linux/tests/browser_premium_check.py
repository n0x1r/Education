"""Optional premium UI verification. Run: python3 tests/browser_premium_check.py.
Requires Playwright + system Chromium or Playwright Chromium; uses temporary data.
"""
import json
import os
from pathlib import Path
import shutil
import sys
import tempfile
import threading
import urllib.request
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from playwright.sync_api import expect, sync_playwright
from rooted.app import create_server, lesson_action
from rooted.curriculum import LESSONS


def run_checks():
    screenshots=Path(os.environ.get('ROOTED_SCREENSHOT_DIR','/workspace' if Path('/workspace').is_dir() else str(Path.cwd()/'browser-artifacts')))
    screenshots.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory() as directory:
        server = create_server(port=0, data_dir=directory)
        worker = threading.Thread(target=server.serve_forever, daemon=True)
        worker.start()
        base = f'http://127.0.0.1:{server.server_port}'
        def get_api(path):
            with urllib.request.urlopen(base + '/api/' + path) as response:
                return json.load(response)
        try:
            with sync_playwright() as p:
                browser = p.chromium.launch(headless=True, executable_path=shutil.which('chromium'))
                page = browser.new_page(viewport={'width':1440,'height':1050},device_scale_factor=1)
                errors=[]
                page.on('pageerror', lambda error:errors.append(str(error)))
                def go(route,heading):
                    page.goto(base+'/#/'+route)
                    page.get_by_role('heading',name=heading,exact=True).wait_for()
                def command(text):
                    page.get_by_label('Lab command',exact=True).fill(text)
                    with page.expect_response(lambda r:r.url==base+'/api/labs' and r.request.method=='POST') as response:
                        page.get_by_role('button',name='Run',exact=True).click()
                    result=response.value.json()
                    assert response.value.ok,result
                    expect(page.get_by_label('Lab command',exact=True)).to_have_value('')
                    expect(page.locator('#mission-output .terminal-command').last).to_contain_text(text)
                    return result
                go('dashboard','Build skills that stay with you.')
                expect(page.locator('.plan-card')).to_have_count(3)
                expect(page.locator('.module-card')).to_have_count(8)
                page.screenshot(path=str(screenshots/'rooted-premium-today.png'),full_page=True)
                page.locator('input[name="daily_goal"][value="10"]').check()
                page.get_by_label('Activity timezone',exact=True).select_option('UTC')
                with page.expect_response(lambda r:r.url==base+'/api/review' and r.request.method=='POST') as response:
                    page.get_by_role('button',name='Save my pace',exact=True).click()
                assert response.value.ok,response.value.text()
                expect(page.locator('.habit-panel [role="progressbar"]')).to_have_attribute('aria-valuemax','10')
                page.reload();page.get_by_role('heading',name='Build skills that stay with you.').wait_for()
                expect(page.locator('input[name="daily_goal"][value="10"]')).to_be_checked()
                expect(page.get_by_label('Activity timezone',exact=True)).to_have_value('UTC')
                assert get_api('review')['settings']=={'daily_goal':10,'timezone':'UTC'}
                # Hold a settings response until after leaving Today; stale callbacks must not redraw it.
                held=[]
                def hold_settings(route):
                    request=route.request
                    if request.method=='POST' and request.post_data_json.get('action')=='settings':
                        held.append((route,route.fetch()))
                        page.evaluate('() => { window.__rootedSettingsHeld = true; }')
                    else:route.continue_()
                page.route('**/api/review',hold_settings)
                with page.expect_request(lambda r:r.url==base+'/api/review' and r.method=='POST'):
                    page.get_by_role('button',name='Save my pace',exact=True).click()
                page.wait_for_function('() => window.__rootedSettingsHeld === true')
                assert held,'Settings response was not intercepted'
                page.get_by_role('link',name='Full learning path',exact=True).click()
                page.get_by_label('Filter lessons',exact=True).wait_for()
                with page.expect_response(lambda r:r.url==base+'/api/review' and r.request.method=='POST') as response:
                    held[0][0].fulfill(response=held[0][1])
                assert response.value.json()['settings']['daily_goal']==10
                expect(page.get_by_label('Filter lessons',exact=True)).to_be_visible()
                assert page.url.endswith('#/curriculum')
                page.unroute('**/api/review',hold_settings)
                first=get_api('review')['queue'][0]
                go('review','Make room for remembering.')
                expect(page.locator('.recall-answer')).to_have_count(0)
                expect(page.locator('[data-rate]')).to_have_count(0)
                page.get_by_role('button',name='Reveal answer',exact=True).click()
                expect(page.locator('.recall-answer h3')).to_have_text(first['answer'])
                expect(page.locator('[data-rate]')).to_have_count(4)
                with page.expect_response(lambda r:r.url==base+'/api/review' and r.request.method=='POST') as response:
                    page.locator('[data-rate="good"]').click()
                assert response.value.json()['result']['card_id']==first['id']
                expect(page.locator('.recall-answer')).to_have_count(0)
                page.reload();page.get_by_role('heading',name='Make room for remembering.').wait_for()
                saved=get_api('review')
                assert saved['today']['reviews']==1 and saved['today']['unique_cards']==1
                assert saved['counts']['scheduled']>=1
                assert all(c['id']!=first['id'] for c in saved['queue'])
                assert saved['streak']['active_today'] is True
                second=saved['queue'][0]
                page.get_by_role('button',name='Reveal answer',exact=True).click()
                with page.expect_response(lambda r:r.url==base+'/api/review' and r.request.method=='POST') as response:
                    page.locator('[data-rate="again"]').click()
                assert response.value.json()['result']['rating']=='again'
                page.get_by_role('heading',name='Worth another look',exact=True).wait_for()
                expect(page.locator('.weak-link').first).to_have_attribute('href','#/lesson/'+second['lesson_id']+'/learn')
                page.reload();page.get_by_role('heading',name='Worth another look',exact=True).wait_for()
                assert get_api('review')['today']['reviews']==2
                lesson=LESSONS[0]
                go('lesson/'+lesson['id']+'/learn',lesson['title'])
                # Immediate bookmark redraw must flush the in-flight note autosave.
                note='A kernel and a distribution are different — remember this.'
                page.get_by_label('Lesson notes',exact=True).fill(note)
                page.locator('[data-bookmark]').click()
                expect(page.locator('[data-bookmark]')).to_have_attribute('aria-pressed','true')
                expect(page.get_by_label('Lesson notes',exact=True)).to_have_value(note)
                page.reload();page.get_by_role('heading',name=lesson['title'],exact=True).wait_for()
                expect(page.get_by_label('Lesson notes',exact=True)).to_have_value(note)
                assert get_api('progress')[lesson['id']]['notes']==note
                expect(page.get_by_role('link',name='Open spaced review',exact=True)).to_have_attribute('href','#/review/'+lesson['module'])
                page.get_by_role('link',name='Open spaced review',exact=True).click()
                page.get_by_role('heading',name='Make room for remembering.').wait_for()
                expect(page.locator('.review-topline')).to_contain_text('Linux fundamentals')
                assert all(c['module']==lesson['module'] for c in get_api('review?module='+lesson['module'])['queue'])
                # Establish existing course data before exercising isolated lab resets.
                for task in lesson['tasks']:
                    lesson_action(server.store,lesson['id'],{'action':'terminal','command':task['command']})
                lesson_action(server.store,lesson['id'],{'action':'read'})
                lesson_action(server.store,lesson['id'],{'action':'note','notes':'Keep this course observation.'})
                lesson_action(server.store,lesson['id'],{'action':'quiz','answers':[q['answer'] for q in lesson['questions']]})
                lesson_action(server.store,lesson['id'],{'action':'complete'})
                go('labs','From “I get it” to “I can do it.”')
                expect(page.locator('.mission-card')).to_have_count(8)
                external=page.locator('.external-lab a');expect(external).to_have_count(3)
                for link in external.all():
                    expect(link).to_have_attribute('target','_blank')
                    assert 'noopener' in link.get_attribute('rel') and link.get_attribute('href').startswith('https://')
                page.locator('a[href="#/labs/streams"]').click()
                page.get_by_label('Lab command',exact=True).wait_for()
                with page.expect_response(lambda r:r.url==base+'/api/labs' and r.request.method=='POST') as response:
                    page.get_by_role('button',name='Check my work',exact=True).click()
                checked=response.value.json()
                assert checked['result']['passed'] is False
                expect(page.locator('.mission-success')).to_have_count(0)
                expect(page.locator('.mission-check:not(.met)')).to_have_count(2)
                assert any('missing or differs' in c['feedback'] for c in checked['state']['checks'])
                rejected=command('sudo id')
                assert rejected['result']['status']>1 and rejected['state']['passed'] is False
                expect(page.locator('#mission-output .terminal-result.error').last).to_be_visible()
                for level in range(1,4):
                    page.get_by_role('button',name=f'Reveal hint {level} of 3',exact=True).click()
                    expect(page.locator('.revealed-hint')).to_have_count(level)
                expect(page.get_by_role('button',name='All hints revealed',exact=True)).to_be_disabled()
                assert command('cat logs/app.log | grep ERROR > errors.txt')['result']['status']==0
                assert command('cat errors.txt | wc -l > error-count.txt')['state']['passed'] is True
                page.get_by_text('Mission accomplished.',exact=True).wait_for()
                page.get_by_role('button',name='Check my work',exact=True).click()
                page.get_by_text('Mission accomplished.',exact=True).wait_for()
                page.reload();page.get_by_text('Mission accomplished.',exact=True).wait_for()
                expect(page.locator('.revealed-hint')).to_have_count(3)
                page.locator('.mission-files summary').click()
                expect(page.locator('.mission-files')).to_contain_text('~/errors.txt')
                expect(page.locator('.mission-files')).to_contain_text('~/error-count.txt')
                page.screenshot(path=str(screenshots/'rooted-premium-lab.png'),full_page=True)
                go('labs/casework','Organize a working case')
                command('touch keep-this.txt')
                other_before=get_api('labs')['states']['casework']
                review_before=get_api('review');course_before=get_api('progress')
                go('labs/streams','Turn a noisy log into a report')
                page.get_by_role('button',name='Reset this workspace',exact=True).click()
                dialog=page.get_by_role('dialog');expect(dialog).to_be_visible()
                page.get_by_role('button',name='Keep my work',exact=True).click()
                expect(dialog).not_to_be_visible()
                page.get_by_text('Mission accomplished.',exact=True).wait_for()
                page.get_by_role('button',name='Reset this workspace',exact=True).click()
                page.locator('[data-confirm-mission-reset="streams"]').click()
                expect(page.locator('#mission-reset-dialog')).not_to_be_visible()
                expect(page.locator('.mission-success')).to_have_count(0)
                expect(page.locator('.revealed-hint')).to_have_count(0)
                labs=get_api('labs')
                assert labs['states']['streams']['history']==[] and labs['states']['streams']['hints_used']==0
                assert labs['states']['casework']==other_before
                assert get_api('progress')==course_before
                assert get_api('progress')[lesson['id']]['notes']=='Keep this course observation.'
                assert get_api('review')['counts']==review_before['counts'] and get_api('review')['today']['reviews']==2
                page.set_viewport_size({'width':390,'height':844})
                for route,heading in [('dashboard','Build skills that stay with you.'),('review','Make room for remembering.'),('labs','From “I get it” to “I can do it.”'),('labs/streams','Turn a noisy log into a report')]:
                    go(route,heading)
                    assert page.evaluate('() => document.documentElement.scrollWidth <= window.innerWidth'),route
                page.screenshot(path=str(screenshots/'rooted-premium-mobile.png'),full_page=True)
                assert not errors,errors
                browser.close()
            print('Premium browser passed: Today preferences, recall scheduling/persistence, weak links, module review, outcome missions, failure feedback, hints, isolated resets, external links and 390px layouts. Screenshots: rooted-premium-*.png')
        finally:
            server.shutdown();server.server_close();worker.join()


if __name__=='__main__':run_checks()
