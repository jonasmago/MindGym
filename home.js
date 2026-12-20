'use strict';
if (document.documentElement.dataset.view === 'roadmap') {
  document.getElementById('roadLink').setAttribute('aria-current','page');
} else {
  // Seed the artwork so that sliding the control moves the same particles.
  let seed=7342;
  function random(){seed=seed*16807%2147483647;return seed/2147483647;}
  const particles=Array.from({length:18500},(_,i)=>{
    const r=random()**1.45, arm=(i%3)*2*Math.PI/3;
    const scatter=(random()+random()+random()-1.5);
    return {r,angle:arm+6.5*r+scatter*(.24+.065/(.05+r)),drift:random()*6.28,
      height:random()+random()-1,light:random()**5,size:.48+random()**8*1.6};
  });
  const canvas=document.getElementById('cosmos'), ctx=canvas.getContext('2d');
  const strength=document.getElementById('strength');
  function paint(){
    const w=canvas.clientWidth,h=canvas.clientHeight, dpr=Math.min(devicePixelRatio,2);
    canvas.width=w*dpr;canvas.height=h*dpr;
    ctx.scale(dpr,dpr);
    ctx.translate(w*.5,h*.49);ctx.rotate(-.42);
    const scale=Math.min(w*.48,h*.71), k=strength.value/100;
    ctx.globalCompositeOperation='lighter';
    function glow(radius,color){
      const gradient=ctx.createRadialGradient(0,0,0,0,0,radius);
      gradient.addColorStop(0,color);gradient.addColorStop(1,'transparent');
      ctx.fillStyle=gradient;ctx.fillRect(-radius,-radius,2*radius,2*radius);
    }
    ctx.save();ctx.scale(1,.58);glow(scale*.98,'#21568766');glow(scale*.32,'#ffa96588');ctx.restore();
    for(const p of particles){
      const a=p.angle+(1-k)*p.drift;
      const x=Math.cos(a)*scale*(p.r+(1-k)*.22*p.height);
      const y=scale*(.48*p.r*Math.sin(a)+p.height*(.029+.33*(1-k)));
      const size=p.size*(.72+.35*k);
      ctx.fillStyle=p.r<.18 || p.light>.90?'#ffd290':p.r<.55?'#caedff':'#72c8ff';
      ctx.globalAlpha=(.18+p.light*.78)*(1-p.r**6);
      ctx.fillRect(x,y,size,size);
    }
    ctx.globalAlpha=k;
    glow(scale*.098,'#ffbc76b0');
  }
  strength.oninput=paint;
  new ResizeObserver(paint).observe(canvas);
  paint();

  function draw(group,tag,attrs){
    const node=document.createElementNS('http://www.w3.org/2000/svg',tag);
    for(const [key,value] of Object.entries(attrs))node.setAttribute(key,value);
    document.getElementById(group).append(node);
  }
  function branch(x,y,angle,len,n){
    const u=x+Math.sin(angle)*len,v=y-Math.cos(angle)*len;
    draw('tree','path',{d:'M'+x+' '+y+' L'+u+' '+v,stroke:'#101f21','stroke-width':n*1.1,'stroke-linecap':'round'});
    if(n>1){
      for(const sign of [-1,1])branch(u,v,angle+sign*(.32+.43*random()),len*(.68+.15*random()),n-1);
    }else{
      for(let i=0;i<7;i++)draw('tree','circle',{cx:u+random()*22-11,cy:v+random()*20-10,r:random()*4+1,fill:['#95d5a7','#498b74','#ffd491','#1c554c'][i%4],opacity:.7});
    }
  }
  branch(170,136,0,33,7);
  for(let i=0;i<160;i++)draw('stars','circle',{cx:random()*360,cy:random()*160,r:random(),fill:'#c7e4ff',opacity:random()});
  for(const [cx,cy] of [[65,55],[109,45],[145,63],[183,71],[202,114],[269,107],[293,52]]){
    for(const [r,fill] of [[20,'url(#halo)'],[3,'#fff6ca']])draw('stars','circle',{cx,cy,r,fill});
  }
  for(let i=0;i<65;i++){
    const d='M0 '+(65+i*.6)+' C120 '+(-140+i*4)+' 230 '+(330-i*5)+' 360 '+(30+i);
    draw('waves','path',{d,fill:'none',stroke:i<33?'#74ead8':'#c4a9ff',opacity:.2+Math.sin(i*.1)**2*.46});
  }
}
