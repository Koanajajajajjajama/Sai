"""Browser test with synthetic image and isolated local database. No external AI calls."""
import io, os, sys, time, tempfile, subprocess, urllib.request
from pathlib import Path
from PIL import Image, ImageDraw
from playwright.sync_api import sync_playwright, expect
ROOT=Path(__file__).resolve().parents[1]
shots=ROOT/'qa'/'screenshots'; shots.mkdir(parents=True,exist_ok=True)
with tempfile.TemporaryDirectory() as tmp:
    env=dict(os.environ)
    for key in ('OPENAI_API_KEY','GEOCODER_URL','GEOCODER_API_KEY','SMTP_HOST','SMTP_FROM','PUBLIC_BASE_URL','RENDER_EXTERNAL_HOSTNAME'):env.pop(key,None)
    env.update(DATABASE_URL='sqlite:///'+str(Path(tmp)/'browser.db'),GEOLENS_HOSTED='0',GEOLENS_ALLOWED_HOSTS='localhost,127.0.0.1')
    server=subprocess.Popen([sys.executable,'-m','uvicorn','app:app','--host','127.0.0.1','--port','8765'],cwd=ROOT,env=env,stdout=subprocess.DEVNULL,stderr=subprocess.STDOUT)
    try:
        for i in range(80):
            try:
                with urllib.request.urlopen('http://127.0.0.1:8765/healthz',timeout=1) as res:
                    if res.status==200:break
            except Exception:time.sleep(.25)
        else:raise RuntimeError('Local server did not become ready.')
        im=Image.new('RGB',(4000,3000),'#88b7db'); draw=ImageDraw.Draw(im)
        draw.rectangle((700,1300,3300,2350),fill='#e7b177');draw.ellipse((900,2000,1500,2600),fill='#202838');draw.ellipse((2600,2000,3200,2600),fill='#202838')
        img=Path(tmp)/'synthetic-car.jpg';im.save(img,'JPEG',quality=88)
        with sync_playwright() as p:
            browser=p.chromium.launch()
            ctx=browser.new_context(viewport={'width':1440,'height':900},accept_downloads=True)
            page=ctx.new_page();errors=[];page.on('pageerror',lambda err:errors.append(str(err)))
            page.goto('http://127.0.0.1:8765/')
            expect(page.locator('#heading')).to_have_text('Welcome back.')
            page.screenshot(path=shots/'01-login-desktop.png',full_page=True)
            page.locator('#switch').click()
            page.locator('input[name=name]').fill('Photo Explorer')
            page.locator('input[name=email]').fill('browser-test@example.test')
            page.locator('input[name=password]').fill('browser-test-password-123')
            page.locator('input[name=confirm]').fill('browser-test-password-123')
            page.screenshot(path=shots/'02-register-desktop.png',full_page=True)
            page.locator('#submit').click()
            expect(page.locator('#user-name')).to_have_text('Photo',timeout=15000)
            expect(page.locator('#service-status')).to_contain_text('AI provider not configured.')
            page.locator('#files').set_input_files(str(img))
            expect(page.locator('#analysis-status')).to_have_text('partial',timeout=30000)
            expect(page.locator('#results')).to_contain_text('LOCATION NOT AVAILABLE')
            expect(page.locator('#image-preview')).to_contain_text('4000 × 3000')
            expect(page.locator('#total')).to_have_text('1')
            page.screenshot(path=shots/'03-dashboard-desktop.png',full_page=True)
            with page.expect_download() as dl:page.get_by_role('link',name='↓ PDF').click()
            pdf=Path(tmp)/'report.pdf';dl.value.save_as(pdf);assert pdf.read_bytes().startswith(b'%PDF')
            page.locator('#search').fill('synthetic-car');expect(page.locator('#gallery')).to_contain_text('synthetic-car.jpg')
            page.locator('#search').fill('notfound');expect(page.locator('#gallery')).to_contain_text('No matching analyses')
            page.locator('#search').fill('')
            page.locator('#theme').click();expect(page.locator('body')).to_have_class('light')
            page.screenshot(path=shots/'04-light-theme.png',full_page=True)
            page.locator('#theme').click()
            page.locator('#logout').click()
            expect(page.locator('#heading')).to_have_text('Welcome back.')
            page.locator('input[name=email]').fill('browser-test@example.test')
            page.locator('input[name=password]').fill('browser-test-password-123')
            page.locator('#submit').click()
            expect(page.locator('#total')).to_have_text('1',timeout=15000)
            page.set_viewport_size({'width':390,'height':844})
            page.screenshot(path=shots/'05-dashboard-mobile.png',full_page=True)
            assert page.evaluate('document.documentElement.scrollWidth <= document.documentElement.clientWidth + 2'), 'Mobile layout overflows'
            assert not errors,errors
            page.locator('#delete-password').fill('browser-test-password-123')
            page.once('dialog',lambda d:d.accept())
            page.get_by_role('button',name='Delete account',exact=True).click()
            expect(page.locator('#heading')).to_have_text('Welcome back.',timeout=10000)
            browser.close()
            print('Browser smoke passed: registration, login, auto upload of 12MP image, history, PDF download, search, theme, mobile layout, logout and account deletion.')
    finally:
        server.terminate()
        try:server.wait(timeout=5)
        except subprocess.TimeoutExpired:server.kill()
