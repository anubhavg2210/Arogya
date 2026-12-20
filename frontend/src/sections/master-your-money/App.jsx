import React from 'react';

const DemoLink = () => <a className="demo-link" href="#app">Open ArogyaNav</a>;

export default function App() {
  return <main>
    <section className="master-money" aria-label="Master your money">
      <div className="folders" aria-hidden="true">
        <div className="folder back-one"><img src="https://assets.21st.dev/42nd/studio/ebebe67565026362b0ad75150f4f9ba65d9242d0c5a2eb34feeaf3eea1faf25a/assets/folder1_blank.png" alt="" /></div>
        <div className="folder back-two"><img src="https://assets.21st.dev/42nd/studio/ebebe67565026362b0ad75150f4f9ba65d9242d0c5a2eb34feeaf3eea1faf25a/assets/folder2_blank.png" alt="" /></div>
        <div className="folder back-three"><img src="https://assets.21st.dev/42nd/studio/ebebe67565026362b0ad75150f4f9ba65d9242d0c5a2eb34feeaf3eea1faf25a/assets/folder3_blank.png" alt="" /></div>
        <img className="front-folder" src="https://assets.21st.dev/42nd/studio/ebebe67565026362b0ad75150f4f9ba65d9242d0c5a2eb34feeaf3eea1faf25a/assets/folder4.png" alt="" />
      </div>
      <div className="desktop-content">
        <h2>
          <span className="line line-one"><strong>TRIAGE YOUR SYMPTOMS.</strong></span>
          <span className="line line-two"><span className="chef picture"><img src="https://assets.21st.dev/42nd/studio/ebebe67565026362b0ad75150f4f9ba65d9242d0c5a2eb34feeaf3eea1faf25a/assets/chef-hands.png" alt="Care preparation" /></span><strong>KNOW THE COST.</strong><span className="flowers picture"><img src="https://assets.21st.dev/42nd/studio/ebebe67565026362b0ad75150f4f9ba65d9242d0c5a2eb34feeaf3eea1faf25a/assets/flowers.png" alt="Care planning" /></span></span>
          <span className="line line-three"><span>NOW NAVIGATE</span><span className="stickers picture"><img src="https://assets.21st.dev/42nd/studio/ebebe67565026362b0ad75150f4f9ba65d9242d0c5a2eb34feeaf3eea1faf25a/assets/stickers.png" alt="" /></span></span>
          <span className="line line-four"><span className="card picture"><img src="https://assets.21st.dev/42nd/studio/ebebe67565026362b0ad75150f4f9ba65d9242d0c5a2eb34feeaf3eea1faf25a/assets/card-relay-debit-plane-copper.png" alt="Coverage check" /></span><span className="star picture"><img src="https://assets.21st.dev/42nd/studio/ebebe67565026362b0ad75150f4f9ba65d9242d0c5a2eb34feeaf3eea1faf25a/assets/sticker-copper-star.png" alt="" /></span><span className="above">YOUR</span><span className="money picture"><img src="https://assets.21st.dev/42nd/studio/ebebe67565026362b0ad75150f4f9ba65d9242d0c5a2eb34feeaf3eea1faf25a/assets/money-2.png" alt="" /></span><span className="above">CARE.</span></span>
        </h2>
        <div className="footer"><span style={{fontWeight:800,fontSize:'1.4rem',color:'#fff',letterSpacing:'-0.02em'}}>ArogyaNav</span><DemoLink /></div>
      </div>
      <img className="mobile-tabs" src="https://assets.21st.dev/42nd/studio/ebebe67565026362b0ad75150f4f9ba65d9242d0c5a2eb34feeaf3eea1faf25a/assets/tabs.png" alt="" /><div className="mobile-content"><h2>TRIAGE<br/>SYMPTOMS.<br/>KNOW THE COST.</h2><div className="mobile-stickers"><img src="https://assets.21st.dev/42nd/studio/ebebe67565026362b0ad75150f4f9ba65d9242d0c5a2eb34feeaf3eea1faf25a/assets/money-2.png" alt=""/><img src="https://assets.21st.dev/42nd/studio/ebebe67565026362b0ad75150f4f9ba65d9242d0c5a2eb34feeaf3eea1faf25a/assets/stickers.png" alt=""/></div><p>NOW NAVIGATE<br/>YOUR CARE.</p><DemoLink/></div>
    </section>
  </main>;
}
