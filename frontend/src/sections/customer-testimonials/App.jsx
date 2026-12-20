import React, {useEffect, useRef, useState} from 'react';
import './style.css';

// Example care navigation scenarios grounded in ArogyaNav's actual backend capabilities.
const testimonials = [
 ['ABHA vs. PM-JAY', "Ask if ABHA covers surgery and ArogyaNav immediately clarifies that ABHA is a digital health ID—not health insurance—while checking PM-JAY rules separately.", true, 6],
 ['Chest X-Ray Savings', "Compare Bhopal imaging centers: ₹280–₹320 at diagnostic clinics vs. ₹550 average hospital price, with NABL accreditation and turnaround hours.", false],
 ['Knee Replacement Cost', "View stored govt (₹65k base), trust (₹1.25L), and private (₹2.00L) benchmarks alongside our ML itemized breakdown for base, diagnostics, meds, and follow-up.", true, -5],
 ['Hindi & Hinglish Triage', "Type 'mujhe khasi ho rhi hai' or 'घुटने में दर्द' to route to Pulmonology or Orthopedics with safe home care and red-flag ER warnings.", false],
 ['BHEL & CGHS Rules', "Check HOSP_006 (Kasturba Hospital BHEL) or AIIMS Bhopal with entitlement-based room rules and no false room-cap flags.", false],
 ['Prescription OCR', "Upload a printed prescription to extract medicines locally with RapidOCR and match them to Jan Aushadhi generic salts.", true, 4],
 ['LFT Fasting Safety', "When lab_test_prices.csv leaves fasting_required blank for LFT, ArogyaNav displays 'Confirm with lab' instead of guessing 'No'.", false],
 ['Emergency Directory', "Access 108/112 helplines, ambulance contacts, emergency hospitals, and blood bank snapshot stock filtered by blood group.", true, 18],
];

// Integrate a damped spring so interrupted transitions keep their momentum.
function useSpring(target, stiffness, damping, delay = 0) {
 const ref=useRef(null), current=useRef({...target}), velocity=useRef(Object.fromEntries(Object.keys(target).map(k=>[k,0]))), dest=useRef(target);
 useEffect(()=>{const timer=setTimeout(()=>{dest.current=target},delay);return()=>clearTimeout(timer)},[JSON.stringify(target),delay]);
 useEffect(()=>{let id,prev=performance.now();const tick=now=>{let dt=Math.min((now-prev)/1000,.032);prev=now;let steps=Math.ceil(dt/.008);for(let i=0;i<steps;i++)for(const k in dest.current){let v=velocity.current[k],x=current.current[k];v+=(stiffness*(dest.current[k]-x)-damping*v)*dt/steps;current.current[k]=x+v*dt/steps;velocity.current[k]=v;}if(ref.current){const v=current.current;ref.current.style.transform=`translateY(${v.y||0}px) rotateX(${v.rotate||0}deg) scale(${v.scale??1})`; }id=requestAnimationFrame(tick)};id=requestAnimationFrame(tick);return()=>cancelAnimationFrame(id)},[]);
 return ref;
}
function Card({item,index,hovered,onHover,leaving,onDone,entry}) {
 const targetY=leaving? index*200+300:index*200;
 const outer=useSpring({y:entry?targetY-50:targetY},300,80,index*100);
 useEffect(()=>{if(leaving){const t=setTimeout(onDone,2200);return()=>clearTimeout(t)}},[leaving]);
 const active=hovered?.name===item[0];
 const inner=useSpring({y:active?-80:hovered?(index<hovered.index?-40:40):0,rotate:active?0:-20,scale:active?1.02:1},300,25);
 return <div ref={outer} className="card-position" style={{zIndex:leaving?1:undefined}} onMouseEnter={()=>!leaving&&onHover({name:item[0],index})} onMouseLeave={()=>onHover(null)}>
 <article ref={inner} className="testimonial" style={{zIndex:active?10:1}}>
 {item[2]&&<img className="stars" src="https://assets.21st.dev/42nd/studio/fe2459f474d05d84060168b5772c27342b37f297e8481ad9158049a6bb70e4a7/assets/stars-pink.png" width="200" height="70" alt="Five stars" style={{rotate:`${item[3]}deg`}}/>}
 <img className="quote-icon" src="https://assets.21st.dev/42nd/studio/fe2459f474d05d84060168b5772c27342b37f297e8481ad9158049a6bb70e4a7/assets/quote.svg" width="20" height="20" alt=""/>
 <p className="quote">"{item[1]}"</p>
 <p className="attribution"><span>{item[0]}</span>, <em>ArogyaNav</em></p>
 </article></div>;
}
export default function App(){
 const [order,setOrder]=useState(testimonials),[hover,setHover]=useState(null),[exit,setExit]=useState(null);

 useEffect(()=>{if(hover)return;let timer;const start=()=>{clearInterval(timer);if(!document.hidden)timer=setInterval(()=>setOrder(old=>{setExit(old[6]);return [old[old.length-1],...old.slice(0,-1)]}),3000)};start();document.addEventListener('visibilitychange',start);return()=>{clearInterval(timer);document.removeEventListener('visibilitychange',start)}},[hover]);
 return <main className="testimonials-section" aria-label="Customer testimonials"><div className="testimonial-stage" onMouseLeave={()=>setHover(null)}><div className="stack">
 {order.slice(0,7).map((item,index)=><Card key={item[0]} item={item} index={index} hovered={hover?{name:hover.name,index:hover.index}:null} onHover={setHover}/>)}
 {exit&&!order.slice(0,7).includes(exit)&&<Card key={exit[0]} item={exit} index={6} hovered={null} leaving onHover={()=>{}} onDone={()=>setExit(null)}/>}
 </div></div></main>
}
