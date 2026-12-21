"""Offline solo audio checks. Uses Chromium Web Audio with a mock signal stream."""
from pathlib import Path
from playwright.sync_api import sync_playwright


def test_sound():
    with sync_playwright() as pw:
        browser = pw.chromium.launch(args=['--enable-unsafe-swiftshader', '--mute-audio'])
        page = browser.new_page(viewport={'width': 1280, 'height': 820})
        page.set_default_timeout(20000)
        errors = []
        page.on('pageerror', lambda error: errors.append(str(error)))
        # Step audio manually instead of tying tests to the WebGL frame rate.
        page.add_init_script("""window.WebSocket=class {send(){} close(){}};
          const raf=requestAnimationFrame;
          window.requestAnimationFrame=f=>f.name==='frame'?0:raf(f);""")
        page.route('http://mindgym.test/**', lambda r: r.fulfill(
            path=Path(__file__).with_name('index.html'), content_type='text/html'))
        page.goto('http://mindgym.test/play?simulate=solo#galaxy')
        ev = page.evaluate
        page.click('#tugSound')
        menu = page.locator('.soloSound')

        def pick(text):
            if text in ('Fixed', 'Higher', 'Lower'):
                menu.get_by_text(text, exact=True).click()
            else:
                menu.locator('button').filter(has_text=text).first.click()

        assert ev("single && simMode==='solo' && soloPitch==='Lower'")
        pick('Tones')
        ev("""() => {
          window.sampleLevel=v=>{
            $('soloLevel').value=v;$('soloLevel').oninput();
            updateSignal(0); S.a=T.a;snd.next=0;updateSound();
          };
          sampleLevel(100);
        }""")
        page.wait_for_function('snd.n.a.oscs.every(o=>o.detune.value < -570)')
        pick('Higher')
        ev('sampleLevel(100)')
        page.wait_for_function('snd.n.a.oscs.every(o=>o.detune.value > 570)')
        pick('Fixed')
        ev('sampleLevel(100)')
        page.wait_for_function('Math.abs(snd.n.a.oscs[0].detune.value)<10 && snd.n.a.g.gain.value>.23')
        pick('Lower')
        pick('Pulse')
        menu.get_by_role('slider', name='Preview solo level').press('Home')
        assert ev("$('soloLevel').value==='0'")
        # Inspect the actual scheduled strikes at both ends of each curve.
        ev("""window.measure=level=>{
          const play=strike, taps=[];
          let now=0;
          try {
            strike=(hz,pan)=>taps.push([now,hz,pan]);
            resetPulse();
            for(let i=0;i<320;i++){
              now=i/100;soloTap(now,soloMapping(level,soloPitch,soloTicks));
            }
            return taps;
          } finally { strike=play; }
        }""")
        for mode, first, last in [('Pulse', .36, 1.44), ('Compass', 1.44, .36), ('Even taps', .72, .72)]:
            pick(mode)
            for level, interval, pitch in [(0, first, 392), (1, last, 196)]:
                taps = ev(f'measure({level})')
                assert abs(taps[1][0]-interval) < .011, taps
                assert abs(taps[0][1]-pitch) < .01 and taps[0][2] == 0
        pick('Tones')
        ev('sampleLevel(100)')
        page.wait_for_function('snd.n.a.oscs[0].detune.value < -570')
        ev("""() => {
          closeMenu();setSimMode('off');
          window.feedAudio=(names,fresh=true)=>{
            live=true;heartbeat=performance.now();
            const players=names.map(name=>({name,ready:true,fresh,calibrated:true,
              levels:new Proxy({},{get:()=>.8}),raw:{}}));
            onData({players,calibration:{active:false},pairs:[],stale:[]});
            session.since-=3000;
            snd.next=0;updateSound();
          };
          feedAudio(['A'],false);
        }""")
        page.wait_for_function('snd.n.out.gain.value<.01')
        ev("feedAudio(['A']);feedAudio(['A','B']);feedAudio(['A','B'])")
        page.wait_for_function('!single && Math.abs(snd.n.a.oscs[0].detune.value)<2 && snd.n.a.p.pan.value<-.8')
        assert ev('snd.n.b.p.pan.value>.8 && !soloAudio(modes[mode])')
        ev("setMode(modes.findIndex(m=>m.tug));setSingle(true)")
        assert not ev('soloAudio(modes[mode])')
        assert not errors, errors
        browser.close()


if __name__ == '__main__':
    test_sound()
    print('Solo pitch, pulse timing and stereo recovery passed')
