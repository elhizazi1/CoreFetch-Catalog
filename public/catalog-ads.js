'use strict';
(()=>{
  // This script is injected only into authorized public HTML responses.
  if(location.origin!=='https://corefetch.siwane.xyz')return;
  const nonce=document.currentScript?.nonce;if(!nonce)return;
  const slots={'catalog-home':'5428029294','catalog-home-secondary':'7720606988','catalog-detail':'2007659033','catalog-detail-secondary':'3046864807'};
  const publisher='ca-pub-8266760443476569';
  const states=[...document.querySelectorAll('.cf-display-ad[data-manual-ad-ready="true"]')]
    .filter(ad=>slots[ad.dataset.adPlacement]===ad.dataset.adSlot&&ad.querySelector('[data-ad-content]'))
    .map(ad=>({ad,near:false,pushed:false,failed:false}));
  if(!states.length)return;
  let loading=false,loaded=false,scriptFailed=false;
  const collapse=s=>{s.failed=true;s.ad.classList.add('cf-ad-empty');};
  const eligible=s=>!s.pushed&&!s.failed&&!s.ad.hidden&&s.near&&s.ad.isConnected&&s.ad.getBoundingClientRect().width>=120;
  function load(){
    if(loading||scriptFailed)return;loading=true;
    const script=document.createElement('script');script.nonce=nonce;script.async=true;script.crossOrigin='anonymous';
    script.src='https://pagead2.googlesyndication.com/pagead/js/adsbygoogle.js?client='+publisher;
    script.onerror=()=>{scriptFailed=true;states.forEach(collapse);};
    script.onload=()=>{loaded=true;states.forEach(request);};
    document.head.append(script);
  }
  function request(s){
    if(!eligible(s)||scriptFailed)return;
    if(!loaded){load();return;}
    const unit=document.createElement('ins');unit.className='adsbygoogle';
    unit.dataset.adClient=publisher;unit.dataset.adSlot=s.ad.dataset.adSlot;
    // Responsive display ads adapt to the reserved content width in all layouts.
    // Keep mobile units inside the content container instead of expanding to the viewport.
    unit.dataset.adFormat=s.ad.dataset.adPlacement.startsWith('catalog-home')?'horizontal, rectangle':'auto';
    unit.dataset.fullWidthResponsive='false';
    s.ad.querySelector('[data-ad-content]').replaceChildren(unit);
    const status=new MutationObserver(()=>{if(unit.dataset.adStatus==='unfilled'){collapse(s);status.disconnect();}});
    status.observe(unit,{attributes:true,attributeFilter:['data-ad-status']});
    s.pushed=true;
    try{(window.adsbygoogle=window.adsbygoogle||[]).push({});}catch{collapse(s);}
  }
  for(const s of states){
    if('IntersectionObserver' in window){
      new IntersectionObserver(entries=>{s.near=entries[0]?.isIntersecting??false;request(s);},{rootMargin:'300px 0px'}).observe(s.ad);
    }else{s.near=true;}
    new MutationObserver(()=>request(s)).observe(s.ad,{attributes:true,attributeFilter:['hidden']});
    request(s);
  }
})();
