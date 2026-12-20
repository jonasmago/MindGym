"""Exercise the actual browser controls with synthetic packets and accelerated timers."""
from playwright.sync_api import sync_playwright
from pathlib import Path

with sync_playwright() as p:
    b=p.chromium.launch(args=['--enable-unsafe-swiftshader'])
    a=b.new_page(viewport={'width':1440,'height':880})
    errors=[]
    a.on('pageerror', lambda error: errors.append(error))
    a.add_init_script("""window.WebSocket=class {send(){} close(){}};
    localStorage.setItem('band:Muse-EEG (0000-BBBB)','Spare');
    localStorage.setItem('band:Muse-EEG (0000-AAAA)','First');""")
    a.route('http://mindgym.test/**',lambda route: route.fulfill(
        path=Path(__file__).with_name('index.html'), content_type='text/html'))
    a.goto('http://mindgym.test/#galaxy')
    ev=a.evaluate
    ev("""window.feed=(ids,dirty='')=>{
    live=true;heartbeat=performance.now();
    const players=[...ids].map(id=>({name:'Muse-EEG (0000-'+(id==='s'?'AAAA':'BBBB')+')', ready:!dirty.includes(id),calibrated:true,levels:new Proxy({},{get:()=>.7}),raw:{}}));
    onData({players,calibration:{active:false},pairs:[],stale:[]})
    };feed('s')""")


    def check(expr):
        assert ev(expr), expr
    check("single && !$('links').innerText.includes('Spare')")
    ev("feed('sb','b')")
    check("single && !$('links').innerText.includes('Spare')")
    ev("feed('sb');session.since-=2500;feed('sb')")
    check("!single && !session.confirmed")
    ev("feed('s')")
    check("single && !intent.waiting")
    ev("feed('sb');session.since-=21000;feed('sb');feed('s')")
    check("!single && intent.waiting && !!missingSignal()")
    check("$('links').innerText.includes('Reconnecting') && T.a===.7 && T.b===0")
    ev("feed('sb','b')")
    check("intent.waiting && $('links').innerText.includes('Check fit')")
    ev("feed('sb')")
    check("!single && !intent.waiting")
    ev("feed('s');session.missingSince-=91000;feed('s')")
    check("single && !intent.waiting")
    a.click('#playMode')
    a.get_by_role('button',name='Together',exact=False).click(timeout=2000)
    ev("feed('s')")
    check("!single && intent.waiting")
    a.get_by_role('button',name='Continue solo').click(timeout=2000)
    ev("feed('sb')")
    check("single && players.length===1 && !$('links').innerText.includes('Spare')")
    ev("feed('b')")
    check("players.length===0 && !!missingSignal()")
    ev("setMode(modes.findIndex(m=>m.coop));feed('sb')")
    check("!!syncPause()")
    a.get_by_role('button',name='Use Auto').click(timeout=2000)
    ev("feed('sb');feed('s')")
    check("!!syncPause()")
    a.get_by_role('button',name='Solo Galaxy').click(timeout=2000)
    ev("feed('s')")
    check("single && modes[mode].stars")
    ev("choosePlayer('');setMode(modes.findIndex(m=>m.tug));feed('sb');score[0]=4;feed('s');session.missingSince-=120000;feed('s')")
    check("!!missingSignal() && score[0]===4")
    ev("feed('sb')")
    check("!missingSignal() && score[0]===4")
    ev("setMode(modes.findIndex(m=>m.raw));feed('sb')")
    check("players.length===1 && rawState.names.length===2")
    ev("setMode(modes.findIndex(m=>m.pair));setSimMode('demo');feed('')")
    check("!syncPause() && !$('links').innerText.includes('Spare')")
    ev("""() => {
      setSimMode('off');setMode(modes.findIndex(m=>m.stars));choosePlayer('');
      window.fitFeed=(good, fresh=true)=>{
        live=true;heartbeat=performance.now();
        const players=['AAAA','BBBB'].map(id=>({
          name:'Muse-EEG (0000-'+id+')', ready:good, calibrated:true, fresh,
          sensors:{TP9:good,AF7:good,AF8:false,TP10:good},
          sensorIssues:{AF8:'flat'}, levels:new Proxy({},{get:()=>.7}),raw:{}
        }));
        onData({players,calibration:{active:false},pairs:[],stale:[]});
      };
      fitFeed(true);
    }""")
    a.locator('.fitMeter').first.click(timeout=3000)
    ev("fitFeed(true)")
    check("fitPanel.open && document.querySelectorAll('.fitCard svg').length===2")
    check("$('fitCards').innerText.includes('right eyebrow')")
    ev("fitFeed(false)")
    check("$('links').innerText.includes('Checking signal')")
    ev("for(const name of fitSince.keys())fitSince.set(name,performance.now()-2000);fitFeed(false)")
    check("$('links').innerText.includes('Check fit')")
    ev("fitFeed(true,false)")
    check("$('fitCards').innerText.includes('Waiting for fresh') && !$('fitCards').innerText.includes('right eyebrow')")
    a.click('#fitPreview')
    check("$('fitTitle').textContent.includes('Demo')")
    a.click('#fitClose')
    a.click('#bands')
    a.get_by_role('button',name='Sensor fit',exact=True).click(timeout=3000)
    ev("fitFeed(true)")
    check("fitPanel.open && $('fitCards').innerText.includes('right eyebrow')")
    assert not errors
    print('Session checks passed')
