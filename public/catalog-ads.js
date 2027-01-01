'use strict';
(()=>{
  // Only the authorized Worker can inject this script and mark a manual slot.
  if(location.origin!=='https://corefetch.siwane.xyz')return;
  const nonce=document.currentScript?.nonce;
  if(!nonce)return;
  const slots={'catalog-home':'5428029294','catalog-detail':'2007659033'};
  const ad=document.querySelector('.cf-display-ad[data-manual-ad-ready="true"]');
  const publisher='ca-pub-8266760443476569';
  if(!ad||slots[ad.dataset.adPlacement]!==ad.dataset.adSlot)return;
  const content=ad.querySelector('[data-ad-content]');
  if(!content)return;
  let started=false,near=false,loaded=false,failed=false,pushWhenVisible=()=>{};
  function collapse(){failed=true;ad.classList.add('cf-ad-empty');}
  function request(){
    if(started||failed||ad.hidden||!near||!ad.isConnected||ad.getBoundingClientRect().width<120)return;
    started=true;
    const unit=document.createElement('ins');
    unit.className='adsbygoogle';
    unit.dataset.adClient=publisher;unit.dataset.adSlot=ad.dataset.adSlot;
    unit.dataset.adFormat='auto';unit.dataset.fullWidthResponsive='true';
    content.replaceChildren(unit);
    const status=new MutationObserver(()=>{
      if(unit.dataset.adStatus==='unfilled'){collapse();status.disconnect();}
    });
    status.observe(unit,{attributes:true,attributeFilter:['data-ad-status']});
    const script=document.createElement('script');
    script.nonce=nonce;script.async=true;script.crossOrigin='anonymous';
    // The owner must first verify the Google-certified site's consent message
    // configuration. Google handles consent and advertising eligibility.
    script.src='https://pagead2.googlesyndication.com/pagead/js/adsbygoogle.js?client='+publisher;
    script.onerror=collapse;
    script.onload=()=>{
      if(loaded||failed)return;
      loaded=true;
      // Do not request an ad into a hidden slot, including a search/filter
      // change while the provider's script is loading.
      pushWhenVisible();
    };
    let pushed=false;
    pushWhenVisible=()=>{
      if(!loaded||failed||pushed||ad.hidden||!near||!ad.isConnected)return;
      pushed=true;
      try{(window.adsbygoogle=window.adsbygoogle||[]).push({});}catch{collapse();}
    };
    new MutationObserver(pushWhenVisible).observe(ad,{attributes:true,attributeFilter:['hidden']});
    document.head.append(script);
  }
  if('IntersectionObserver' in window){
    new IntersectionObserver(entries=>{near=entries[0]?.isIntersecting??false;request();pushWhenVisible();},
      {rootMargin:'300px 0px'}).observe(ad);
  }else{near=true;}
  new MutationObserver(request).observe(ad,{attributes:true,attributeFilter:['hidden']});
  request();
})();
