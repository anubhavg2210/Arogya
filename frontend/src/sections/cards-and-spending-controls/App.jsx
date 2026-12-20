import {useEffect,useRef,useState} from 'react';

const skins = ['travel','metal','orange','green'];
const ease = x => x < .5 ? 2*x*x : 1-Math.pow(-2*x+2,2)/2;
const clamp = x => Math.max(0,Math.min(1,x));

function Card({skin,index,angle}) {
  return <div className={`card-layer layer-${index}`} style={{transform:`translateZ(${index}px) rotateX(${angle}deg)`}}>
    <div className={`bank-card ${skin}`}>
      <div className="card-details">
        <img className="chip" src="https://assets.21st.dev/42nd/studio/31b7ae3d205805a7c9749ef910a931bed01c8d4fbc09dffe33762931eeee8353/assets/chip.png" alt="Card chip"/>
        <div className="card-brand"><span>ArogyaNav</span><span style={{fontWeight:700,fontSize:'0.78rem',letterSpacing:'0.04em'}}>RULE ENGINE</span></div>
      </div>
    </div>
  </div>;
}
function Transaction({name,amount,offset}) {
  return <div className="transaction" style={{transform:`translateY(${offset}%)`}}><span className="transaction-icon"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.5"><rect x="3" y="5" width="18" height="14" rx="2"/><path d="M3 9h18M7 15h4"/></svg></span><div className="transaction-copy"><span>{name}</span><small>Coverage Rule</small></div><span className="amount">{amount}</span></div>;
}
export default function App(){
  const section=useRef(null), target=useRef(0), current=useRef(0), transition=useRef(null);
  const [position,setPosition]=useState(0),[scrollPosition,setScrollPosition]=useState(0);
  useEffect(()=>{
    let frame;
    const change = delta => {target.current=Math.max(-300,Math.min(900,target.current+delta));setScrollPosition(target.current);transition.current={from:current.current,to:target.current,start:performance.now()};};
    const wheel=e=>{e.preventDefault();change(e.deltaY);};
    const key=e=>{if(['ArrowDown','ArrowUp','PageDown','PageUp','Home'].includes(e.key)){e.preventDefault();if(e.key==='Home')change(-target.current);else change(({ArrowDown:60,ArrowUp:-60,PageDown:300,PageUp:-300})[e.key]);}};
    let touchY=0;const touchstart=e=>touchY=e.touches[0].clientY;const touchmove=e=>{e.preventDefault();const y=e.touches[0].clientY;change(touchY-y);touchY=y;};
    const tick=now=>{const t=transition.current;if(t){const p=clamp((now-t.start)/2000);current.current=t.from+(t.to-t.from)*(1-Math.pow(1-p,4));setPosition(current.current);if(p===1)transition.current=null;}frame=requestAnimationFrame(tick);};
    frame=requestAnimationFrame(tick);const el=section.current;el.addEventListener('wheel',wheel,{passive:false});el.addEventListener('touchstart',touchstart,{passive:true});el.addEventListener('touchmove',touchmove,{passive:false});window.addEventListener('keydown',key);
    return()=>{cancelAnimationFrame(frame);el.removeEventListener('wheel',wheel);el.removeEventListener('touchstart',touchstart);el.removeEventListener('touchmove',touchmove);window.removeEventListener('keydown',key);};
  },[]);
  // This isolated scene continues the original four-panel scroll timeline at panel three.
  const time=(1800+position)/2700*5.9;
  const angles=[0,...[3.75,3.5,3.25].map(start=>-90*ease(clamp(time-start)))];
  const travelY=-30-20*ease(clamp((time-4.75)/.5));
  return <main ref={section} className="cards-section" aria-label="Cards and spending controls">
    <div className="section-layout">
      <div className="copy-panel" style={{transform:`translateY(${-scrollPosition}px)`}}>
        <img className="scribble" src="https://assets.21st.dev/42nd/studio/31b7ae3d205805a7c9749ef910a931bed01c8d4fbc09dffe33762931eeee8353/assets/scribble-filter.png" alt=""/>
        <div className="copy"><h1>Coverage rules without fine-print surprises.</h1><p>Check PM-JAY, CGHS, BHEL, LIC, and Private Floaters deterministically—with room-cap alerts and an explicit ABHA-is-not-insurance guard.</p><a href="#app">Check Your Coverage <svg viewBox="0 0 16 16" aria-hidden="true"><path d="m6 3 5 5-5 5"/></svg></a></div>
      </div>
      <div className="graphic" aria-label="Coverage scheme rules and checks">
        <div className="card-carrier" style={{transform:`translateY(${travelY}%)`}}><div className="stack-space">
          <div className="travel-shadow"><Card skin={skins[0]} index={0} angle={0}/><div className="transactions"><Transaction name="ABHA Health ID" amount="Not Insurance" offset={-250*(1-(1-Math.pow(1-clamp((time-4.75)/1),2)))}/><Transaction name="PM-JAY · AIIMS" amount="Likely Covered" offset={-250*(1-(1-Math.pow(1-clamp((time-4.9)/1),2)))}/></div></div>
          {skins.slice(1).map((skin,i)=><Card key={skin} skin={skin} index={i+1} angle={angles[i+1]}/>)}
        </div></div>
      </div>
    </div>
  </main>
}
