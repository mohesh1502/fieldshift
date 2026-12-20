import tempfile,os
from pathlib import Path
from playwright.sync_api import sync_playwright,expect
from fieldshift import compare,load,write_report

root=Path(__file__).resolve().parent
with tempfile.TemporaryDirectory() as tmp,sync_playwright() as pw:
    b=pw.chromium.launch(executable_path=os.getenv('CHROME_BIN','/usr/bin/google-chrome'),chromium_sandbox=True,args=["--disable-background-networking"])
    for width in [360,1280]:
        ctx=b.new_context(viewport=dict(width=width,height=820),offline=True,service_workers='block')
        issues=[]
        ctx.on('request',lambda r:issues.append(r.url) if not r.url.startswith('file:') else None)
        page=ctx.new_page()
        page.on('console',lambda m:issues.append(m.text) if m.type=='error' else None)
        page.on('pageerror',lambda e:issues.append(str(e)))
        page.on('websocket',lambda w:issues.append('socket'))
        def show(n,rows):
            dest=Path(tmp)/f'{width}-{n}.html';write_report(dest,rows);page.goto(dest.as_uri())
            assert page.evaluate('document.documentElement.scrollWidth<=innerWidth')
            assert not issues,issues
        show(1,compare(load(root/'before.json'),load(root/'after.json')))
        out=page.locator('output')
        expect(out).to_have_text('5 of 5 changed paths')
        page.locator('select').select_option(label='types')
        expect(page.locator('article')).to_have_count(2)
        page.locator('input').fill('date');expect(page.locator('article')).to_have_count(1)
        page.locator('input').fill('nonsense');expect(out).to_have_text('No matching paths')
        page.locator('button[type=reset]').click();expect(page.locator('article')).to_have_count(5)
        show(2,compare({},dict({str(i):i for i in range(20)},**{'</div><img>':'value','!'*900:True})))
        expect(page.locator('img')).to_have_count(0)
        page.locator('#next').press('Enter');expect(out).to_be_focused();expect(page.locator('article')).to_have_count(2)
        page.locator('#prev').press('Enter');expect(out).to_be_focused();expect(page.locator('article')).to_have_count(20)
        show(3,[]);expect(out).to_have_text('No observed changes')
        ctx.close();assert not issues,issues
        print(width,'PASS 3 fixtures; filters, empty, reset, pagination, long and hostile keys, CSP, fit, offline')
    b.close()
