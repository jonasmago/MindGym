"""Offline Practice regression checks. Run with python3 smoke_practice.py."""
from pathlib import Path

from playwright.sync_api import sync_playwright


def test_practice():
    with sync_playwright() as pw:
        browser = pw.chromium.launch(args=['--enable-unsafe-swiftshader'])
        page = browser.new_page(viewport={'width': 1440, 'height': 900})
        page.set_default_timeout(3500)
        errors = []
        page.on('pageerror', lambda e: errors.append(str(e)))
        page.add_init_script("window.WebSocket=class {send(){} close(){}}")
        page.route('http://mindgym.test/**', lambda route: route.fulfill(
            path=Path(__file__).with_name('index.html'), content_type='text/html'))
        ev = page.evaluate
        click = page.click
        page.goto('http://mindgym.test/#practice')
        ev("""() => {
          window.logs=()=>Object.keys(localStorage).filter(k=>k.startsWith('practice.v1.log.'))
            .map(k=>JSON.parse(localStorage[k]));
          window.feed=(t,v=.5,ready=true,calibration={active:false})=>{
            live=true; heartbeat=performance.now();
            const p={name:'Muse-X',ready,calibrated:true,sampleTime:t,fresh:true,
                     sensors:{TP9:ready,TP10:ready,AF7:ready,AF8:false},
                     levels:new Proxy({},{get:()=>v}),raw:{}};
            onData({players:[p],calibration,pairs:[],stale:[]});
          };
          feed(0);
        }""")
        click('#pstart')
        ev("""() => {
          for(let i=0;i<=160;i++)feed(i/4);
          feed(40.25,.5,false);
          for(let i=0;i<=40;i++)feed(41+i/4);
          feed(51);feed(54);
        }""")
        click('#psky')
        click('#pend')
        score, = ev('logs()')
        assert score['clean'] == score['inside'] == 50 and score['best'] == 40, score
        assert score['measured']==50.25 and score['goodTime']==37.5, score
        click('#pjournal')
        assert '75% of sensor readings usable' in page.inner_text('#journalItems')
        assert '0:50' in page.inner_text('#journalItems')
        click('#pclose')
        page.select_option('#puser', 'add')
        page.fill('#personName', 'Alex')
        page.press('#personName', 'Enter')
        click('#pjournal')
        assert 'No saved practice' in page.inner_text('#journalItems')
        click('#pclose')
        ev('feed(60)')
        page.wait_for_function("document.querySelector('#pcue').textContent.includes('Calibrate')")
        page.select_option('#puser', 'guest')

        ev("""() => {
          practice.expectCalibration();
          feed(61,.5,true,{active:true,seconds:30,remaining:1,eyes:'open',
            tracks:[{name:'Muse-X',state:'collecting',clean:29}]});
          feed(62,.5,true,{active:false,result:'done',eyes:'open',completed:['Muse-X']});
        }""")
        page.wait_for_timeout(1450)
        ev('feed(63)')
        click('#pstart')
        ev("for(let i=0;i<=244;i++)feed(64+i/4,.85)")
        page.wait_for_function("document.querySelector('#ptotal').textContent === '1:01'")
        assert page.title() == 'Practice — Mind Gym'
        assert not page.locator('#pwork, #pbreak, #pcheck, #attention').count()
        click('#pend')
        page.select_option('#puser', 'me')
        page.select_option('#puser', 'guest')
        ev('feed(130)')
        page.wait_for_function("document.querySelector('#pcue').textContent.includes('Calibrate')")

        click('#ptry')
        page.wait_for_timeout(500)
        click('#ptry')
        assert ev('logs()') == [score]
        page.reload()
        click('#pjournal')
        assert '0:50' in page.inner_text('#journalItems')
        assert not errors, errors
        browser.close()


if __name__ == '__main__':
    test_practice()
    print('Practice checks passed')
