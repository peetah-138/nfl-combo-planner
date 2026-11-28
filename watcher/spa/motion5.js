/* Polish round 2 (motion5): one small thing, a scroll hairline. When the page has scrolled, body gets .scrolled and the top bar
   shows a thin shadow (motion5.css), like Kalshi's header. An IntersectionObserver on a 1px sentinel does it: no scroll listener,
   no timer, so nothing runs while the page is hidden. Display only; an error here is swallowed. */
(function(){try{
 if(typeof IntersectionObserver!=='function'||typeof document==='undefined')return;
 const s=document.createElement('div');s.id='m5sent';s.setAttribute('aria-hidden','true');s.style.cssText='position:absolute;top:0;left:0;width:1px;height:1px;pointer-events:none';
 document.body.insertBefore(s,document.body.firstChild);
 new IntersectionObserver(es=>{const e=es[es.length-1];document.body.classList.toggle('scrolled',!e.isIntersecting);}).observe(s);
}catch(e){}})();
