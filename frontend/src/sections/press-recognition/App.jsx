import { useLayoutEffect, useRef, useState } from 'react';
import './style.css';

const capabilities = [
  '10 Bhopal Hospitals',
  '11 Labs & Imaging Centers',
  '40 Diagnostic Test Prices',
  '29 Treatment Cost Benchmarks',
  '6 Coverage & Scheme Rules',
  'ML Cost Model (R² 0.9289)',
  'Local RapidOCR + EN/HI Triage',
];

export default function App() {
  const group = useRef(null);
  const [duration, setDuration] = useState(32.087109375);
  useLayoutEffect(() => {
    const update = () => setDuration(group.current.getBoundingClientRect().width / 40);
    const observer = new ResizeObserver(update);
    observer.observe(group.current);
    return () => observer.disconnect();
  }, []);
  return (
    <main>
      <section className="press-recognition" aria-label="Dataset and platform scope">
        <p className="press-label"><span className="desktop-label">Built on</span><span className="mobile-label">BUILT ON:</span></p>
        <div className="divider" aria-hidden="true" />
        <div className="logo-window">
          <div className="marquee" style={{ '--duration': `${duration}s` }}>
            {[0, 1].map(copy => (
              <div className="logo-group" ref={copy === 0 ? group : null} key={copy} aria-hidden={copy === 1 ? true : undefined}>
                {capabilities.map(item => <div className="logo" key={item} style={{fontWeight:700,fontSize:'0.95rem',whiteSpace:'nowrap',color:'#1c1b18',opacity:0.8}}>{item}</div>)}
              </div>
            ))}
          </div>
        </div>
      </section>
    </main>
  );
}
