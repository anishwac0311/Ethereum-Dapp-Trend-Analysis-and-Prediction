/* =====================================================================
   Model: how we predict success, shown on the model's own honest
   out-of-fold predictions (model/final_model.py, v3 nested ensemble).
   ===================================================================== */
const XMD = XM.model;
const XBAND = {success:["Likely success","x-bs"], fail:["Likely not","x-bf"], unsure:["Not sure","x-bu"]};
const xBandTag = b=>b?`<span class="x-band ${XBAND[b][1]}">${XBAND[b][0]}</span>`:`<span class="x-na">–</span>`;

function xTaskFig(){ const ph=PHONE(), W=ph?560:980, H=ph?250:210, l=ph?150:200, r=24, iw=W-l-r, X=m=>l+m/13*iw;
  const row=(y,a,b,fill,label,sub)=>`<text x="0" y="${y+14}" style="font:500 14px 'Plus Jakarta Sans';fill:#1A1A1A">${label}</text><text x="0" y="${y+32}" class="ax">${sub}</text><rect x="${X(a)}" y="${y}" width="${X(b)-X(a)}" height="30" fill="${fill}"/>`;
  let g=`<svg viewBox="0 0 ${W} ${H}" role="img" aria-label="What the model sees and what it must call">`;
  for(let m=0;m<=13;m++) g+=`<line x1="${X(m)}" x2="${X(m)}" y1="10" y2="${H-36}" stroke="#EBE7E0"/>`;
  for(let m=0;m<13;m++) g+=`<text class="ax" x="${(X(m)+X(m+1))/2}" y="${H-16}" text-anchor="middle">${m===0?(ph?"L":"Launch"):"M"+m}</text>`;
  g+=row(14,0,3,"#1A1A1A","First look","months 0–2");
  g+=row(64,0,6,"#8E8A82","Second look","months 0–5");
  g+=`<text x="0" y="128" style="font:500 14px 'Plus Jakarta Sans';fill:#1A1A1A">What it must call</text><text x="0" y="146" class="ax">months 10–12</text><rect x="${X(10)}" y="114" width="${X(13)-X(10)}" height="30" fill="#ECE7E0" stroke="#1A1A1A" stroke-dasharray="4 3"/><text x="${(X(10)+X(13))/2}" y="134" text-anchor="middle" style="font:600 13px 'Plus Jakarta Sans';fill:#1A1A1A">success?</text>`;
  return g+`</svg>`; }
function xFoldFig(){ const yrs=[2020,2021,2022,2023,2024], tests=[2021,2022,2023,2024], cnt=f=>XMD.oof.filter(g=>g.f===f).length;
  return `<div class="x-folds" role="img" aria-label="Each launch year is predicted by a model trained only on earlier years">${tests.map(t=>`<div class="x-fold"><span class="s-mono">Test ${t}</span><div>${yrs.map(y=>`<i class="${y<t?"tr":y===t?"te":""}">${y}</i>`).join("")}</div><em>${cnt(t)} DApps</em></div>`).join("")}
    <div class="x-fkey"><span><i class="tr"></i>Trained on</span><span><i class="te"></i>Predicted, unseen</span></div></div>`; }

function xJourneyFig(sel){ const J=XMD.journey, ph=PHONE(), W=ph?560:980, H=ph?340:300, M={l:52,r:ph?70:90,t:24,b:ph?60:48}, iw=W-M.l-M.r, ih=H-M.t-M.b;
  const lo=.5, hi=.75, X=i=>M.l+i/(J.length-1)*iw, Y=v=>M.t+ih-(v-lo)/(hi-lo)*ih;
  let g=`<svg viewBox="0 0 ${W} ${H}" role="img" aria-label="Score at each modelling step, month 3 and month 6">`;
  [.5,.55,.6,.65,.7,.75].forEach(v=>{ g+=`<line x1="${M.l}" x2="${M.l+iw}" y1="${Y(v)}" y2="${Y(v)}" stroke="#E2DDD4"/><text class="ax" x="${M.l-8}" y="${Y(v)+4}" text-anchor="end">${v.toFixed(2)}</text>`; });
  g+=`<rect x="${X(sel)-iw/(J.length-1)/2}" y="${M.t}" width="${iw/(J.length-1)}" height="${ih}" fill="#ECE7E0"/>`;
  const line=(k,c,w)=>`<polyline points="${J.map((s,i)=>`${X(i)},${Y(s[k])}`).join(" ")}" fill="none" stroke="${c}" stroke-width="${w}" stroke-linejoin="round"/>`;
  g+=line(2,"#A39E95",2)+line(3,"#1A1A1A",2.5);
  J.forEach((s,i)=>{ g+=`<circle cx="${X(i)}" cy="${Y(s[2])}" r="${i===sel?6:4.5}" fill="#A39E95"/><circle cx="${X(i)}" cy="${Y(s[3])}" r="${i===sel?6:4.5}" fill="#1A1A1A"/>`;
    g+=`<text class="ax" x="${X(i)}" y="${M.t+ih+20}" text-anchor="middle">${i+1}</text>`;
    g+=`<rect x="${X(i)-iw/(J.length-1)/2}" y="${M.t}" width="${iw/(J.length-1)}" height="${ih+30}" fill="transparent" data-x="xjs" data-v="${i}" style="cursor:pointer" data-tip="${esc(`${i+1} · ${s[0]}\nMonth 3: ${s[2].toFixed(3)}\nMonth 6: ${s[3].toFixed(3)}`)}"/>`; });
  const e=J.length-1;
  g+=`<text class="axl" x="${X(e)+10}" y="${Y(J[e][3])+4}" fill="#1A1A1A">Month 6</text><text class="axl" x="${X(e)+10}" y="${Y(J[e][2])+4}" fill="#6F6B64">Month 3</text>`;
  g+=`<text class="ax" x="${M.l+iw}" y="${H-6}" text-anchor="end">step · score (grid-mean PR-AUC, higher is better)</text>`;
  return g+`</svg>`; }

/* the band explorer: every out-of-fold prediction as a dot, two thresholds you move */
function xBandStats(G,k,lo,hi){ const P=g=>k==="3"?g.p3:g.p6; let lf=0,lfo=0,ls=0,lso=0,un=0; const ns=G.filter(g=>g.y).length;
  G.forEach(g=>{ const p=P(g); if(p<lo){ lf++; if(!g.y) lfo++; } else if(p>=hi){ ls++; if(g.y) lso++; } else un++; });
  return {n:G.length, cov:(lf+ls)/G.length, acc:(lf+ls)?(lfo+lso)/(lf+ls):null, npv:lf?lfo/lf:null, prec:ls?lso/ls:null, caught:lso, ns, lf, ls, un}; }
function xBandFig(k,lo,hi){ const G=XMD.oof, ph=PHONE(), W=ph?560:980, H=ph?300:260, M={l:ph?96:120,r:16,t:34,b:40}, iw=W-M.l-M.r, X=p=>M.l+p*iw;
  const lane={1:[M.t+6,M.t+76],0:[M.t+96,H-M.b-6]};
  const jit=s=>{ let h=2166136261; for(let i=0;i<s.length;i++) h=Math.imul(h^s.charCodeAt(i),16777619); return ((h>>>0)%1000)/1000; };
  let g=`<svg viewBox="0 0 ${W} ${H}" role="img" aria-label="Each DApp's predicted chance of success, split by what happened">`;
  g+=`<rect x="${X(0)}" y="${M.t-24}" width="${X(lo)-X(0)}" height="${H-M.b-M.t+24}" fill="#EFECE6"/><rect x="${X(hi)}" y="${M.t-24}" width="${X(1)-X(hi)}" height="${H-M.b-M.t+24}" fill="#EFECE6"/>`;
  g+=`<text class="ax" x="${(X(0)+X(lo))/2}" y="${M.t-10}" text-anchor="middle">${X(lo)-X(0)>60?"likely not":""}</text><text class="ax" x="${(X(lo)+X(hi))/2}" y="${M.t-10}" text-anchor="middle">${X(hi)-X(lo)>60?"not sure":""}</text><text class="ax" x="${(X(hi)+X(1))/2}" y="${M.t-10}" text-anchor="middle">${X(1)-X(hi)>80?"likely success":""}</text>`;
  [0,.25,.5,.75,1].forEach(p=>{ g+=`<text class="ax" x="${X(p)}" y="${H-M.b+18}" text-anchor="middle">${pct(p)}</text>`; });
  g+=`<text class="ax" x="${M.l+iw}" y="${H-6}" text-anchor="end">the model's chance of success, at month ${k}</text>`;
  g+=`<text x="0" y="${(lane[1][0]+lane[1][1])/2+4}" style="font:500 13px 'Plus Jakarta Sans';fill:#9C4A26">Was a success</text><text x="0" y="${(lane[0][0]+lane[0][1])/2+4}" style="font:500 13px 'Plus Jakarta Sans';fill:#5A5650">Was not</text>`;
  G.forEach(d=>{ const p=k==="3"?d.p3:d.p6, [a,b]=lane[d.y], y=a+jit(d.k)*(b-a);
    g+=`<circle cx="${X(p).toFixed(1)}" cy="${y.toFixed(1)}" r="3.4" fill="${d.y?"#9C4A26":"#8E8A82"}" fill-opacity="${d.y?.9:.55}" data-tip="${esc(`${d.n}\n${d.c} · launched ${monthLabel(d.lm)}\nModel at month ${k}: ${pct(p)}\n${d.y?"Was a success":"Was not a success"}`)}"/>`; });
  g+=`<line x1="${X(lo)}" x2="${X(lo)}" y1="${M.t-24}" y2="${H-M.b}" stroke="#1A1A1A" stroke-width="1.5"/><line x1="${X(hi)}" x2="${X(hi)}" y1="${M.t-24}" y2="${H-M.b}" stroke="#1A1A1A" stroke-width="1.5"/>`;
  return g+`</svg>`; }

XVIEWS.model=function(){
  const k=S.xk==="3"?"3":"6", thr=XMD.thr[k], lo=S.bLo==null?thr[0]:S.bLo/100, hi=Math.max(lo+.01,S.bHi==null?thr[1]:S.bHi/100);
  const st=xBandStats(XMD.oof,k,lo,hi), def=xBandStats(XMD.oof,k,thr[0],thr[1]), J=XMD.journey, js=S.xjs==null?J.length-1:S.xjs;
  const ev=XMD.eval[k][0], n=XMD.oof.length, ns=XMD.oof.filter(g=>g.y).length, ktog=`<span class="h-tog">${["3","6"].map(x=>`<button class="${x===k?"on":""}" data-x="xk" data-v="${x}" aria-pressed="${x===k}">Month ${x}</button>`).join("")}</span>`;
  const T2=XMD.two_stage.filter(r=>r.split==="test_2024_unseen"), F=XMD.future.slice().sort((a,b)=>b.p3-a.p3), fN=S.xfAll?F.length:12;
  const stat=(b,t,hl)=>`<div class="${hl?"hl":""}"><b>${b}</b><span>${t}</span></div>`;
  return `<main class="study s-wrap x-page x-model">
    <h1 class="s-qtitle">How we <em class="o-word">predict</em> success</h1>
    <p class="s-lede">One question: a year after launch, will this DApp still be a success? Our model answers from its first three months, looks again at month six, and says so when it is not sure.</p>
    <nav class="x-toc" aria-label="On this page">${[["task","The task"],["test","How we test it"],["journey","Seven steps"],["ensemble","The final model"],["bands","“Not sure”"],["two","Month 3, then 6"],["future","2025 launches"]].map(([a,l],i)=>`<button data-x="xjump" data-v="${a}"><span class="s-mono">${i+1}</span>${l}</button>`).join("")}</nav>

    <div class="s-sec" id="x-a-task"><h2>1 · The task</h2></div>
    <figure class="x-fig x-taskfig">${xTaskFig()}</figure>
    <div class="x-two x-explain2"><div class="x-explain"><p><b>Success</b> means that in months 10–12 the DApp still averages at least 1,000 wallets a month, and at least a quarter of its peak in the first three months. A spike that fades does not count.</p>
</div><div class="x-explain"><p>The model only ever sees the first months: at month 3, and again at month 6. Its job is to call what months 10–12 will look like.</p>
      <button class="s-link x-blue" data-go="method">The rule, walked through ›</button></div></div>
    <div class="x-kpis x-kpis4">${stat(comma(n),"DApps launched 2021 – 2024 with a known outcome")}${stat(ns,"of them were a success ("+pct(ns/n)+")")}${stat("15","versions of the success bar we score against")}${stat("40+","models tried along the way")}</div>

    <div class="s-sec" id="x-a-test"><h2>2 · Tested on years it never saw</h2></div>
    <div class="x-two x-split">${xFoldFig()}
      <div class="x-explain"><p>To predict 2023's launches, the model learns only from DApps launched before 2023. We do this for every year from 2021 to 2024 and pool the results. Every score on this page comes from those unseen years.</p>
      <p>With only ${pct(ns/n)} of DApps succeeding, accuracy can mislead: calling every DApp a failure is already right ${pct(1-ns/n)} of the time. So we also report how many successes it finds.</p></div></div>

    <div class="s-sec" id="x-a-journey"><h2>3 · Seven steps to the final model</h2><button class="fold-ic" data-x="iters"><span>Every model we tried</span><i>›</i></button></div>
    <figure class="x-fig">${xJourneyFig(js)}</figure>
    <div class="x-steps">${J.map((s,i)=>`<button class="x-step${i===js?" on":""}" data-x="xjs" data-v="${i}"><span class="s-mono">${i+1}</span>${s[0]}</button>`).join("")}</div>
    <div class="x-stepcard"><span class="s-mono">Step ${js+1} of ${J.length}</span><b>${J[js][0]}</b><p>${J[js][1]}</p>
      <div class="x-stepnums"><span>Month 3 <em>${J[js][2].toFixed(3)}</em>${js?`<small>${(J[js][2]-J[js-1][2]>=0?"+":"−")+Math.abs(J[js][2]-J[js-1][2]).toFixed(3)}</small>`:""}</span><span>Month 6 <em>${J[js][3].toFixed(3)}</em>${js?`<small>${(J[js][3]-J[js-1][3]>=0?"+":"−")+Math.abs(J[js][3]-J[js-1][3]).toFixed(3)}</small>`:""}</span></div></div>
    <p class="x-note">The score is grid-mean PR-AUC: how well the model ranks the real successes above the rest, averaged over 15 versions of the success bar (250 to 5,000 wallets, 15% to 40% of the peak). Guessing scores about ${(ns/n).toFixed(2)}. At month 3 the simple panel forecaster was hard to beat; the extra data mainly helped at month 6.</p>

    <div class="s-sec" id="x-a-ensemble"><h2>4 · The final model: four models, one answer</h2>${ktog}</div>
    <div class="x-ens">
      <div class="x-ens-col"><span class="s-mono">Four members, month ${k}</span>${XMD.members[k].map(m=>`<div class="x-mem"><b>${m}</b><span>${/forecaster|Szabo|AR/.test(m)?"forecaster":"classifier"}</span></div>`).join("")}</div>
      <div class="x-ens-arrow" aria-hidden="true">→</div>
      <div class="x-ens-col"><span class="s-mono">Combine</span><div class="x-mem x-mem2"><b>Average in log-odds</b><span>members are re-chosen for every test year, using only the other years</span></div><div class="x-mem x-mem2"><b>Calibrate</b><span>so 30% means about 30 in 100 really succeed</span></div></div>
      <div class="x-ens-arrow" aria-hidden="true">→</div>
      <div class="x-ens-col"><span class="s-mono">Answer</span><div class="x-mem x-out"><b>${xBandTag("success")}</b><span>chance of ${pct(thr[1])} or more</span></div><div class="x-mem x-out"><b>${xBandTag("unsure")}</b><span>in between</span></div><div class="x-mem x-out"><b>${xBandTag("fail")}</b><span>below ${pct(thr[0])}</span></div></div>
    </div>
    <p class="x-note">A <b>forecaster</b> predicts the wallets at months 10–12 and reads off the chance of clearing the bar. A <b>classifier</b> reads the early signals and gives the chance directly. At month ${k} the ensemble scores ROC-AUC ${ev.auc.toFixed(3)} and is right ${pct(ev["accuracy_at_0.5"])} of the time at a 50% cut-off.</p>

    <div class="s-sec" id="x-a-bands"><h2>5 · When the model says “not sure”</h2>${ktog}</div>
    <p class="x-lead">Each dot is one of the ${n} DApps, placed at the chance the model gave it. Move the two lines: DApps left of the first are called “likely not”, right of the second “likely success”, and the rest are left uncalled.</p>
    <figure class="x-fig">${xBandFig(k,lo,hi)}
      <div class="x-sliders"><label><span class="s-mono">“Likely not” below</span><input type="range" min="1" max="98" value="${Math.round(lo*100)}" data-xin="bLo" id="x-blo"><em>${pct(lo)}</em></label>
        <label><span class="s-mono">“Likely success” from</span><input type="range" min="2" max="99" value="${Math.round(hi*100)}" data-xin="bHi" id="x-bhi"><em>${pct(hi)}</em></label>
        <button class="x-outline" data-x="breset"${S.bLo==null&&S.bHi==null?" disabled":""}>Use the model's lines</button></div></figure>
    <div class="x-kpis x-kpis6">${stat(pct(st.cov),"of DApps get a call",1)}${stat(st.acc==null?"–":pct(st.acc),"of those calls are right",1)}${stat(st.npv==null?"–":pct(st.npv),`of ${st.lf} “likely not” really failed`)}${stat(st.prec==null?"–":pct(st.prec),`of ${st.ls} “likely success” really succeeded`)}${stat(`${st.caught}<small> of ${st.ns}</small>`,"successes caught")}${stat(st.un,"left as “not sure”")}</div>
    <p class="x-note">The model's own lines (${pct(thr[0])} and ${pct(thr[1])}) were chosen on 2021–2023 so that 95% of “likely not” calls and 80% of “likely success” calls hold, then frozen. With them, ${pct(def.cov)} of DApps get a call and ${pct(def.acc)} of those are right. Widen the middle and accuracy rises, but fewer DApps get an answer.</p>

    <div class="s-sec" id="x-a-two"><h2>6 · Call early when sure, look again when not</h2></div>
    <p class="x-lead">The two checkpoints work as a team: act on confident month-3 calls and re-score the rest at month 6. On 2024 launches, which no model saw while being built:</p>
    <div class="x-t2"><div class="x-t2r x-t2h"><span>Policy</span><span>DApps called</span><span>Calls right</span><span>Successes found</span></div>
      ${T2.map(r=>`<div class="x-t2r${/then/.test(r.policy)?" on":""}"><span>${{"always say 'fail'":"Say “fail” to every DApp","month 3 only":"Month 3 only","month 6 only":"Month 6 only"}[r.policy]||"Month 3, then month 6 for the rest"}</span><span>${pct(r.coverage)}</span><span>${pct(r.confident_accuracy)}</span><span><b>${r.successes_caught}</b> of ${r.n_successes}</span></div>`).join("")}</div>
    <p class="x-note">Saying “fail” to everything is right ${pct(T2[0].confident_accuracy)} of the time and finds none of the ${T2[0].n_successes} successes. The two-step policy decides ${pct(T2[3].decided_at_month_3)} of DApps at month 3 and finds ${T2[3].successes_caught} of ${T2[3].n_successes}.</p>

    <div class="s-sec" id="x-a-future"><h2>7 · Scoring the 2025 launches</h2></div>
    <p class="x-lead">These ${F.length} DApps launched in 2025, too recently to know how they end up. Here is what the model says today. Click one to see its curve so far.</p>
    <div class="x-table x-ftable" role="table" aria-label="2025 launches"><div class="x-tr x-th" role="row"><span>DApp</span><span>Launched</span><span>Peak so far</span><span>Month 3</span><span>Month 6</span></div>
      ${F.slice(0,fN).map(d=>`<button class="x-tr" role="row" data-x="dapp" data-v="${d.k}"${XDIR[d.k]?"":" disabled"}><span class="x-nm"><b>${esc(d.n)}</b><em>${d.c}</em></span><span class="x-mono">${monthLabel(d.lm)}</span><span class="x-mono">${fmtN(d.pk)}</span><span class="x-pc"><em>${pct(d.p3)}</em>${xBandTag(d.b3)}</span><span class="x-pc">${d.p6==null?`<span class="x-na">not yet</span>`:`<em>${pct(d.p6)}</em>${xBandTag(d.b6)}`}</span></button>`).join("")}</div>
    ${F.length>12?`<div class="x-more"><button class="x-outline" data-x="xfall">${S.xfAll?"Show the top 12":"Show all "+F.length}</button></div>`:""}
    <p class="x-note">Scored by the production version of the model, which learned from every launch year up to 2024. “Not yet” means fewer than six months of data.</p>

    <div class="x-cta"><b>Think you can read a DApp better?</b><p>Play the same calls on ten real DApps, names hidden, against this model.</p><button class="g-startbtn" data-x="go" data-v="versus">Play you vs the model →</button></div>
  </main>`; };
XACT.xk=t=>{ S.xk=t.dataset.v; S.bLo=S.bHi=null; xRe(); };
XACT.xjs=t=>{ S.xjs=+t.dataset.v; xRe(); };
XACT.breset=()=>{ S.bLo=S.bHi=null; xRe(); };
XACT.xfall=()=>{ S.xfAll=!S.xfAll; xRe(); };
XACT.xjump=t=>{ const el=document.getElementById("x-a-"+t.dataset.v); if(el) el.scrollIntoView({behavior:CALM()?"auto":"smooth",block:"start"}); };
XACT.iters=()=>{ const k=S.xk==="3"?"3":"6", I=XMD.iters[k].filter(r=>r.ap_grid_mean!=null).slice().sort((a,b)=>b.ap_grid_mean-a.ap_grid_mean), mx=I[0].ap_grid_mean;
  const STEP=["Starting points","Better forecasters","Predict a number","Classifier variety","New features","Ensembles"];
  openSheet(`<h3>Every model we tried</h3><span class="s-mono i-sub">Month ${k} · grid-mean PR-AUC, unseen years</span>
    <p>Each row is one model, scored the same way. The final ensemble's members were picked from this list for each test year.</p>
    <div class="x-iters">${I.map(r=>`<div class="x-it"><span><b>${esc(r.description.replace(/^"|"$/g,""))}</b><em>${STEP[r.iteration]||""}</em></span><i><b style="width:${(r.ap_grid_mean/mx*100).toFixed(1)}%"></b></i><em>${r.ap_grid_mean.toFixed(3)}</em></div>`).join("")}</div>`,"i-iters"); };
