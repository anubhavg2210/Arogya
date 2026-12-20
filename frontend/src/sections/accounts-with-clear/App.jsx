import React, {useEffect, useRef, useState} from 'react';

function RollingAmount({value}) {
  const text=value.toLocaleString('en-IN',{minimumFractionDigits:2,maximumFractionDigits:2});
  return <div className="amount rolling" aria-label={'₹'+text}><span>₹</span>{[...text].map((char,i)=><span className="digit-window" key={i}>{/\d/.test(char)?<span className="digit" key={char}>{char}</span>:char}</span>)}</div>;
}
function Account({name,initial,number,savings=false}){
 const [balance]=useState(initial);
 return <article className="account"><div className="account-content"><div className="account-top"><div><p className="label">{savings?'ML Estimate':'Benchmark'}</p><p className="subtle">{name}</p></div>{savings&&<span className="badge">R² 0.9566</span>}</div>{savings?<RollingAmount value={balance}/>:<div className="amount">{'₹'+balance.toLocaleString('en-IN',{minimumFractionDigits:2,maximumFractionDigits:2})}</div>}<div><p className="label">Record ID</p><p className="subtle">{number}</p></div></div></article>
}
export default function App(){
 const ref=useRef(null);const [progress,setProgress]=useState(0);
 useEffect(()=>{let raf;let current=0;let last=performance.now();function frame(now){const target=ref.current?.scrollTop||0;const dt=Math.min(now-last,50);last=now;current+=(target-current)*(1-Math.exp(-dt/330));if(Math.abs(target-current)<.01)current=target;const q=Math.min(1,current/(window.innerHeight*3)*6/1.5);setProgress(q<.5?2*q*q:1-Math.pow(-2*q+2,2)/2);raf=requestAnimationFrame(frame)}raf=requestAnimationFrame(frame);return()=>cancelAnimationFrame(raf)},[]);
 return <main className="section" ref={ref} aria-label="Treatment costs with itemized clarity"><div className="scroll-content"><img className="paper-tear" src="https://assets.21st.dev/42nd/studio/b18add53333cd9255bdac20ed580bdd92828eceb1e603976a7ae73619efa2386/assets/paper-tear.png" alt=""/><div className="layout"><div className="copy-column"><img className="scribble" src="https://assets.21st.dev/42nd/studio/b18add53333cd9255bdac20ed580bdd92828eceb1e603976a7ae73619efa2386/assets/scribble-arrow-1.png" alt=""/><div className="copy"><h1>Treatment costs with itemized clarity.</h1><p>Compare govt, trust, private, and corporate benchmarks alongside ML predictions for base care, diagnostics, medicines, and follow-up.</p><a href="#app">Explore Cost Estimator <svg viewBox="0 0 16 16" aria-hidden="true"><path d="m6 3 5 5-5 5"/></svg></a></div></div><div className="graphic"><div className="accounts-grid">{[
 ['Govt OPD (AIIMS)',20,'COST_005',false],['Trust Cataract',15000,'COST_011',false],['Private Appendectomy',58000,'COST_022',false],['Govt Angioplasty',80000,'COST_023',true],['Private Knee (TKR)',200000,'COST_003',false]
 ].map(([name,initial,number,savings],i)=><div key={name} className={'card-wrap '+(i===4?'payroll':'')} style={{opacity:1-progress,filter:`blur(${progress*10}px)`,transform:`translateX(${(i===0||i===2?-1:1)*50*progress}px)`}}><Account {...{name,initial,number,savings}}/></div>)}<div className="profit" style={{transform:`translateY(${-progress*30}%) scale(${.5+progress*.5})`}}><div className="profit-inset"><Account name="ML Itemized Knee" initial={171040} number="MODEL_V1" savings/></div></div></div></div></div></div></main>
}
