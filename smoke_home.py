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
        assert page.locator('#views a').count() == 11
        for width in (320, 390, 840, 1024, 1200, 1440):
            page.set_viewport_size({'width': width, 'height': 850})
            assert page.evaluate('document.body.scrollWidth<=innerWidth'), width
        page.locator('#strength').press('Home')
        assert page.input_value('#strength') == '0'
        page.click('#roadLink')
        assert page.title() == 'Roadmap — Mind Gym'
        assert page.locator('#roadmap').is_visible()
        assert page.locator('meta[property="og:title"]').get_attribute('content') == page.title()
        assert page.request.get(base + '/preview.png').headers['content-type'] == 'image/png'
        page.click('a[href*="game=hoop"]')
        page.wait_for_function("document.title.includes('Resonance Hoop') && document.title.includes('demo')")
        page.click('#top a')
        page.wait_for_selector('#home')
        page.click('a[href="/play?fit=live#galaxy"]')
        page.wait_for_selector('#fitPanel[open]')
        page.goto(base + '/?demo#practice')
        page.wait_for_selector('#practice:not([hidden])')
        assert 'Demo' in page.inner_text('#pprivacy')
        page.goto(base + '/#galaxy')
        page.wait_for_function("document.title==='Galaxy — Mind Gym'")
        assert not errors, errors
        browser.close()


if __name__ == '__main__':
    check_home(sys.argv[1] if len(sys.argv) > 1 else 'http://localhost:8876')
    print('Homepage and roadmap checks passed')
