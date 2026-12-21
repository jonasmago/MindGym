"""Exercise the landing pages and the game handoff on a running Mind Gym hub."""
import sys

from playwright.sync_api import sync_playwright


def check_home(base):
    with sync_playwright() as pw:
        browser = pw.chromium.launch(args=['--enable-unsafe-swiftshader'])
        page = browser.new_page()
        page.set_default_timeout(6500)
        errors = []
        page.on('pageerror', lambda e: errors.append(str(e)))
        # Keep tests isolated from live streams and any other connected players.
        page.add_init_script("window.WebSocket=class {send(){} close(){}}")
        page.goto(base + '/')
        assert page.locator('#home').is_visible()
        assert page.locator('nav a[target="_blank"]').get_attribute('href') == 'https://ideaflow.io/mindgym'
        assert page.locator('#views a').count() == 11
        for width in (320, 390, 840, 1024, 1200, 1440):
            page.set_viewport_size({'width': width, 'height': 850})
            assert page.evaluate('document.body.scrollWidth<=innerWidth'), width
        page.locator('#strength').press('Home')
        assert page.input_value('#strength') == '0'
        page.click('a[href="/homepages"]')
        assert page.locator('.compare a').count() >= 9
        for v in ('v1', 'v2', 'v3', 'v4', 'v5', 'v6', 'v7', 'v8', 'v9'):
            page.goto(base + '/homepages/' + v)
            assert page.locator('nav [aria-current]').inner_text() == v.upper()
            assert page.request.get(base + '/homepages/' + v + '/preview.png').ok
            if v in ('v6', 'v7', 'v8', 'v9'):
                assert {'v6': 'meditation', 'v7': 'has plans.', 'v8': 'Mind Gym', 'v9': 'Mind Gym'}[v] in page.inner_text('h1')
                assert not page.locator('#views').count()
            else:
                assert page.locator('#tree path').count() > 0
            if v == 'v9':
                page.click('.mg-open')
                assert page.locator('#local[open]').is_visible()
                page.keyboard.press('Escape')
            if v == 'v3':
                page.click('#duo button:first-child')
                page.click('#duo button:last-child')
                page.wait_for_function("document.querySelector('#duo output').textContent.includes('1 of 7')")
            if v in ('v5','v6','v7','v8', 'v9'):
                first, second = page.locator('.mg-inputs button').all()
                first.click()
                assert page.eval_on_selector('#mg-time', 'el=>el.value') == 0
                second.click()
                page.wait_for_function("document.getElementById('mg-count').textContent.startsWith('1 /')")
                page.click('#mg-reset')
                assert page.inner_text('#mg-count').startswith('0 /')
            if v == 'v4':
                page.locator('#minutes').press('End')
                assert page.inner_text('#amount') == '120 min'
        assert page.request.get(base + '/homepages/v404').status == 404
        page.goto(base + '/')
        page.click('#roadLink')
        assert page.title() == 'Roadmap — Mind Gym'
        assert page.locator('#roadmap').is_visible()
        assert page.locator('#roadmap #eye-gazing').is_visible()
        assert 'interbrain synchrony' in page.inner_text('#eye-gazing h3')
        assert page.locator('meta[property="og:title"]').get_attribute('content') == page.title()
        assert page.request.get(base + '/preview.png').headers['content-type'] == 'image/png'
        page.click('a[href*="game=hoop"]')
        page.wait_for_function("document.title.includes('Resonance Hoop') && document.title.includes('demo')")
        assert page.locator('#top a[target="_blank"]').get_attribute('href') == 'https://ideaflow.io/mindgym'
        page.click('#top a[href="/"]')
        page.wait_for_selector('#home')
        page.click('a[href="/play?fit=live#galaxy"]')
        page.wait_for_selector('#fitPanel[open]')
        page.goto(base + '/?demo#practice')
        page.wait_for_selector('#practice:not([hidden])')
        page.wait_for_selector('#pprivacy:has-text("Demo")')
        page.goto(base + '/#galaxy')
        page.wait_for_function("document.title==='Galaxy — Mind Gym'")
        assert not errors, errors
        browser.close()


if __name__ == '__main__':
    check_home(sys.argv[1] if len(sys.argv) > 1 else 'http://localhost:8876')
    print('Homepage and roadmap checks passed')
