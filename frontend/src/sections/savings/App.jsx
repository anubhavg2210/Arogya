import {useEffect,useRef,useState} from 'react';

// Each column rolls independently, starting at the cents side of the balance.
function Digit({value,delay}) {
  const previous=useRef(value);
  const [frame,setFrame]=useState({value,old:value,id:0});
  useEffect(()=>{
    const from=Number(previous.current),to=Number(value);
    previous.current=value;
    if(from===to)return;
    let step=from,interval;
    const timeout=setTimeout(()=>{
      interval=setInterval(()=>{
        const old=step;
        step+=to>from?1:-1;
        setFrame(f=>({value:String(step),old:String(old),id:f.id+1}));
        if(step===to)clearInterval(interval);
      },80);
    },delay);
    return ()=>{clearTimeout(timeout);clearInterval(interval)};
  },[value,delay]);
  return <span className="digit"><span key={frame.id} className={frame.id?'digit-pair rolling':'digit-pair'}><span>{frame.old}</span><span>{frame.value}</span></span></span>;
}
function SavingsCard(){
  const [balance]=useState(300);
  const text=balance.toLocaleString('en-IN',{minimumFractionDigits:2,maximumFractionDigits:2});
  const chars=[...text];
  return <div className="savings-card" aria-label="Diagnostic lab savings illustration">
    <div className="card-content">
      <div className="card-heading"><div><p className="label">Imaging &amp; Labs</p><p className="subtle">Chest X-Ray (PA View)</p></div><span className="badge">Save 45%</span></div>
      <div className="balance" aria-label={`Lab price ₹${text}`}><span>₹</span>{chars.map((c,i)=>/\d/.test(c)?<Digit key={chars.length-i} value={c} delay={chars.slice(i+1).filter(x=>/\d/.test(x)).length*50}/>:<span key={chars.length-i}>{c}</span>)}</div>
      <div><p className="label">Hospital Avg: ₹550</p><p className="subtle">LAB_009 · NABL</p></div>
    </div>
  </div>
}
export default function App(){
 return <main><section className="savings" aria-labelledby="savings-heading"><div className="layout"><div className="copy-column"><img className="scribble" src="https://assets.21st.dev/42nd/studio/9107398e9c824f64a29010a1bbf0d03375a6a796ff9564087828774850c15cd5/assets/scribble-arrow-2.png" alt=""/><div className="copy"><h1 id="savings-heading">Diagnostic &amp; imaging savings you can verify.</h1><p>Compare pathology and imaging prices (X-Ray, Ultrasound, MRI, CT Scan) across 11 Bhopal centers against average hospital rates.</p><a href="#app">Search Labs &amp; Imaging<svg width="14" height="14" viewBox="0 0 24 24" aria-hidden="true"><path d="m9 5 7 7-7 7" fill="none" stroke="currentColor" strokeWidth="2"/></svg></a></div></div><div className="visual"><SavingsCard/></div></div></section></main>
}
