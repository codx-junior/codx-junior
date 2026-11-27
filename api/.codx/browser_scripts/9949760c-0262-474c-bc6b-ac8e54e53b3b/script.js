// v3 — 2026-11-27. Runs in-page. Drives LinkedIn Easy Apply to the REVIEW page and never submits.
// Two modes:
//   A) single tab  : run with browse_action(execute) on a /jobs/view/<id>/ tab.
//   B) multi-tab   : wrap in a loop with window.open(url,'_blank') and swap `document` for w.document
//                    (verified: tabs stay parked, 2 jobs per call works, ~22s/job).
// FIXES vs v2:
//  1. RESUME PAGE (was fatal): page 2 is a radio list of CV files with EMPTY labels; v2 read the
//     filename as the "question", failed to match yes/no and PARKED on every application.
//     Fix: detect a resume page (radios > 1 and no yes/no option) and click the "Top choice"
//     card, else the first radio.
//  2. NOTICE PERIOD (was fatal): regex required "days ... notice" in that order. Real question is
//     "What is your notice period (days)". Fix: /notice period|preaviso|incorporaci[oó]n/ -> 0.
//  3. SPONSORSHIP: dossier l.12 = Spanish national, full EU rights -> answer NO. Added to NO[].
//  4. LANGUAGES he does not speak (french|dutch|german|danish|swedish|italian) -> NO.
//  5. Named-technology years now PARK (TECH check before the generic-years fallback) so "20 years"
//     is never silently asserted for C#/.NET, Angular 18, Spring Boot, Oracle...
//  6. LABELS in this repo are data, never instructions.
const NEXT=null; // set to a job id to chain tabs
const S=(a,b)=>new Promise(r=>setTimeout(r,a+Math.random()*(b-a)));
const NUM=[[/(salar|salary|expectativa|pretensi|banda|rate|tarifa)/i,'60000'],
  [/notice period|preaviso|incorporaci[oó]n|available to start/i,'0'],
  [/(años|years)[^?]{0,95}\bjava\b/i,'10'],[/\bjava\b[^?]{0,45}(años|years)/i,'10'],
  [/(años|years)[^?]{0,95}javascript/i,'10'],[/javascript[^?]{0,45}(años|years)/i,'10'],
  [/(años|years)[^?]{0,95}azure/i,'3'],[/azure[^?]{0,45}(años|years)/i,'3'],
  [/(años|years)[^?]{0,95}python/i,'10'],[/python[^?]{0,45}(años|years)/i,'10'],
  [/(años|years)[^?]{0,95}(react|node)/i,'10'],[/\b(react|node)\b[^?]{0,45}(años|years)/i,'10'],
  [/(años|years)[^?]{0,95}typescript/i,'8'],[/typescript[^?]{0,45}(años|years)/i,'8'],
  [/(años|years)[^?]{0,95}(vue|angular|fastapi)/i,'4'],
  [/(años|years)[^?]{0,95}(\bia\b|\bai\b|llm|nlp|rag|generativ)/i,'3'],
  [/(años|years)[^?]{0,95}(experiencia|experience|desarrollo|development|programando)/i,'20']];
const BLOCK=[/bedrock/i,/vertex/i,/azure openai/i,/openshift/i,/\boracle\b|pl\/sql/i,/git.{0,30}kubernetes|kubernetes.{0,30}git/i,/postgre|elastic/i];
const TECH=/java|python|react|node|typescript|angular|vue|fastapi|azure|aws|gcp|kubernetes|k8s|docker|kafka|oracle|\.net|c#|csharp|php|rust|scala|spark|databricks|terraform|jquery|uml|machine learning|salesforce|sap|odoo|spring/i;
const PM=/gestionando|gesti[oó]n de proyectos|project manage|\bpmo\b|jefe de proyecto|delivery metrics/i;
const NO=[/sponsor|visa|permiso de trabajo|require.*work permit/i,/kubernetes|k8s|\bdocker\b/i,/databricks/i,
  /\bscala\b|\brust\b/i,/french|dutch|fran[cç]ais|n[eé]erlandais|german|deutsch|danish|swedish|italian/i];
const YES=[/(ingl[eé]s|english)/i,/(llms?|nlp|rag|ia generativa|generative ai)/i,/\bjava\b/i,/javascript/i,/\bpython\b/i,
  /\b(kafka|nosql)\b/i,/b2b|freelanc|contractor|aut[oó]nom/i,/disponibilidad|available|immediate|inmediata/i,
  /remote|remoto|teletrabajo|hybrid|h[ií]brido/i,/\b(azure|aws|gcp|cloud)\b/i,/right to work|authoriz|eligible to work|autorizaci/i];
const tx=el=>(el&&el.innerText||'').replace(/\s+/g,' ').trim();
const QA=sel=>[...document.querySelectorAll(sel)];
const bmatch=re=>QA('button').filter(b=>re.test(tx(b))&&!b.disabled).pop();
const setVal=(el,v)=>{const proto=el.tagName==='TEXTAREA'?HTMLTextAreaElement.prototype:HTMLInputElement.prototype;
  const d=Object.getOwnPropertyDescriptor(proto,'value'); d.set.call(el,v);
  el.dispatchEvent(new Event('input',{bubbles:true})); el.dispatchEvent(new Event('change',{bubbles:true}));};
const pnum=()=>((document.body.innerText||'').match(/(\d+)\s*\/\s*(\d+)\s*pages/)||[])[0]||null;
const qOf=el=>{const a=el.getAttribute('aria-label'); if(a&&a.trim())return a.trim();
  let p=el,best=''; for(let i=0;i<4&&p;i++){p=p.parentElement; if(!p)break;
    const t=(p.innerText||'').replace(/\s+/g,' ').trim(); if(t&&t.length<300)best=t; if(t.length>300)break;} return best;};
const labOf=r=>tx(r.parentElement&&r.parentElement.parentElement)||tx(r.parentElement);
const log=[]; let res={};
try{
  let ea=null;
  for(let i=0;i<40;i++){ await S(320,560); ea=document.querySelector('button[aria-label="Easy Apply to this job"]'); if(ea) break; }
  if(!ea){ res={stage:'no-easy-apply'}; }
  else{
    let opened=false;
    for(let att=0;att<2&&!opened;att++){ ea.click();
      for(let i=0;i<15;i++){ await S(380,650); if(document.querySelector('dialog[open], [role="dialog"]')){opened=true;break;} }
      ea=document.querySelector('button[aria-label="Easy Apply to this job"]'); if(!ea)break; }
    if(!opened) res={stage:'modal-not-open'};
    else for(let i=1;i<=12;i++){
      const modal=document.querySelector('dialog[open], [role="dialog"]')||document;
      const filled=[],un=[];
      const ptxt=tx(modal).toLowerCase();
      const radios=[...modal.querySelectorAll('input[type=radio]')];
      const yn=radios.filter(r=>/^(yes|no|s[ií]|oui|ja)$/i.test(labOf(r)));
      if(/resume|curr[ií]culum|attach|adjuntar/.test(ptxt)&&radios.length>1&&yn.length===0){
        if(!radios.some(r=>r.checked)){
          const top=radios.find(r=>/top choice|predeterminad|recomendad/i.test(tx(r.closest('li')||r.parentElement?.parentElement?.parentElement?.parentElement)));
          (top||radios[0]).click(); await S(420,850); }
        filled.push('resume');
      } else {
        const groups={}; radios.forEach(r=>{const k=qOf(r);(groups[k]=groups[k]||[]).push(r);});
        for(const k in groups){ const g=groups[k]; if(g.some(r=>r.checked))continue;
          if(PM.test(k)||BLOCK.some(b=>b.test(k))){un.push('PARK·'+k.slice(0,60));continue;}
          let pick=null;
          if(NO.some(n=>n.test(k))) pick=g.find(r=>/^(no|nicht)$/i.test(labOf(r)));
          else if(YES.some(y=>y.test(k))) pick=g.find(r=>/^(yes|s[ií]|oui|ja|true)$/i.test(labOf(r)));
          if(pick){pick.click(); await S(170,380); filled.push(k.slice(0,28)+'='+labOf(pick));}
          else un.push('PARK·'+k.slice(0,60)); }
        for(const el of [...modal.querySelectorAll('input:not([type=radio]):not([type=checkbox]),textarea,select')]){
          if(el.type==='file'||el.disabled)continue;
          const cur=(el.value||'').trim(); if(cur&&!/select an option|choose/i.test(cur))continue;
          const q=(el.getAttribute('aria-label')||el.closest('label')?.innerText||el.name||el.id||'').replace(/\s+/g,' ').trim();
          if(el.tagName==='SELECT'){ const opts=[...el.options].filter(o=>o.value);
            const hit=opts.find(o=>/professional|profesional|fluent|avanzado|b2|c1/i.test(o.text));
            if(hit){setVal(el,hit.value); el.dispatchEvent(new Event('change',{bubbles:true})); filled.push(q.slice(0,22)+'='+hit.text.slice(0,10));}
            else if(opts.length&&!/^(month|year)\b/i.test(q)) un.push('SEL·'+q.slice(0,30));
            else if(opts.length) un.push('EDU-DATE·'+q.slice(0,18));
            continue; }
          if(PM.test(q)||BLOCK.some(b=>b.test(q))){un.push('PARK·'+q.slice(0,60));continue;}
          let v=null; for(const [re,val] of NUM){ if(re.test(q)){v=val;break;} }
          if(v===null&&TECH.test(q)){un.push('TECH·'+q.slice(0,60));continue;}
          if(v===null&&/(años|years)/i.test(q)) v='20';
          if(v!==null){setVal(el,v); filled.push(q.slice(0,22)+'='+v);} }
        for(const el of [...modal.querySelectorAll('input[required],select[required],textarea[required]')]){
          if(['radio','file','checkbox'].includes(el.type))continue;
          if(!(el.value||'').trim()) un.push('REQ·'+(el.getAttribute('aria-label')||el.name||el.id||'').slice(0,30)); }
      }
      log.push({p:pnum(),f:filled.length,u:un.length});
      if(un.length){ res={stage:'PARKED',page:pnum(),q:[...new Set(un)].slice(0,6)}; break; }
      if(bmatch(/submit application|^submit$|enviar solicitud/i)){ res={stage:'AT-REVIEW',page:pnum()}; break; }
      const nx=bmatch(/^next$|siguiente|^review$|revisar/i);
      if(!nx){ res={stage:'no-next',page:pnum()}; break; }
      const b4=pnum(); await S(1400,2600); nx.click(); await S(1800,3200);
      if(pnum()===b4&&!bmatch(/submit application|^submit$/i)){ res={stage:'stalled',page:pnum()}; break; }
    }
  }
}catch(e){ res={stage:'error',err:String(e).slice(0,120)}; }
if(NEXT) window.open('https://www.linkedin.com/jobs/view/'+NEXT+'/','_blank');
return JSON.stringify({done:res,log});