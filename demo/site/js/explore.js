/* =====================================================================
   Explore: the market by category, every DApp (directory + profile sheet),
   and the data tables. Built from data_more.js (demo/script/build_more.py).
   ===================================================================== */
const XE = XM.explore;
const XMON = XE.months;
const XLIFE = {sustained:["Sustained","#3860BE"], gradual_decline:["Gradual decline","#1A1A1A"], flash:["Flash","#F37338"], never_adopted:["Never adopted","#D1CDC7"], other:["Unclear","#696969"]};
const XMEAS = {wallets:["Wallets","active wallets"], tx:["Transactions","transactions"], gas:["Gas","gas used"], dapps:["Active DApps","DApps with activity"], new:["Launches","new DApps launched"]};
const XDIR = Object.fromEntries(XE.dir.map(d=>[d.k,d]));
const xLifeDot = l=>{ const L=XLIFE[l]||XLIFE.other; return `<span class="x-life"><i style="background:${L[1]}"></i>${L[0]}</span>`; };
const xOutcome = d=>d.s===1?`<span class="m-tag x-ok">Success</span>`:d.s===0?`<span class="x-no">Not a success</span>`:d.lm>="2025"?`<span class="x-na">Too new</span>`:`<span class="x-na">Not judged</span>`;
/* a full monthly series for one DApp, on the calendar */
function xSeries(k){ const s=XE.series[k]; return s?{start:s.start, w:s.w, tx:s.tx}:null; }
function xSpark(k,w=120,h=26){ const s=xSeries(k); if(!s) return ""; const n=XMON.length, mx=Math.max(...s.w,1);
  const pts=s.w.map((v,i)=>`${((s.start+i)/(n-1)*w).toFixed(1)},${(h-2-(v/mx)*(h-4)).toFixed(1)}`).join(" ");
  return `<svg class="x-spark" viewBox="0 0 ${w} ${h}" aria-hidden="true"><line x1="0" x2="${w}" y1="${h-1}" y2="${h-1}" stroke="#E2DDD4"/><polyline points="${pts}" fill="none" stroke="#1A1A1A" stroke-width="1.2" vector-effect="non-scaling-stroke"/></svg>`; }

/* ---------- the market by category ---------- */
/* a round top for an axis split in four: 1.2M, not 1.18M */
function xNice(v){ const e=Math.pow(10,Math.floor(Math.log10(v))), f=v/e; return [1,1.2,1.6,2,2.4,3,4,5,6,8,10].find(s=>s>=f)*e; }
function xEcoVal(cat,m,i){ const E=XE.eco[cat]; return E?E[m][i]||0:0; }
function xEcoShare(cat,m,i){ const t=CATS.reduce((a,c)=>a+xEcoVal(c,m,i),0); return t?xEcoVal(cat,m,i)/t:0; }
XVIEWS.market=function(){
  const m=XMEAS[S.xm]?S.xm:"wallets", cat=CATS.includes(S.xc)?S.xc:"DeFi", share=S.xmode==="share", n=XMON.length;
  const mon=S.xmon==null||S.xmon>=n?n-1:S.xmon, val=(c,i)=>share?xEcoShare(c,m,i):xEcoVal(c,m,i), fv=v=>share?pct(v):fmtN(v);
  const ph=PHONE(), W=ph?560:980, H=ph?440:380, M={l:ph?52:60,r:ph?96:120,t:30,b:44}, iw=W-M.l-M.r, ih=H-M.t-M.b;
  const mx=xNice(Math.max(...CATS.flatMap(c=>XMON.map((_,i)=>val(c,i))),1e-9)), X=i=>M.l+i/(n-1)*iw, Y=v=>M.t+ih-v/mx*ih;
  let g=`<svg viewBox="0 0 ${W} ${H}" role="img" aria-label="${XMEAS[m][0]} by category, ${monthLabel(XMON[0])} to ${monthLabel(XMON[n-1])}">`;
  for(let k=0;k<=4;k++){ const v=mx*k/4; g+=`<line x1="${M.l}" x2="${M.l+iw}" y1="${Y(v)}" y2="${Y(v)}" stroke="#E2DDD4"/><text class="ax" x="${M.l-8}" y="${Y(v)+4}" text-anchor="end">${k?fv(v):0}</text>`; }
  [...new Set(XMON.map(x=>x.slice(0,4)))].forEach(yr=>{ const i=XMON.indexOf(yr+"-01"); if(i>=0) g+=`<text class="ax" x="${X(i)}" y="${M.t+ih+20}" text-anchor="middle">${yr}</text>`; });
  [["terra","Terra"],["dencun","Dencun"]].forEach(([k,l])=>{ const i=XMON.indexOf(D.meta[k]); if(i>=0) g+=`<line x1="${X(i)}" x2="${X(i)}" y1="${M.t-8}" y2="${M.t+ih}" stroke="#8E8A82" stroke-dasharray="3 4"/><text class="ax" x="${X(i)+5}" y="${M.t-12}">${l}</text>`; });
  g+=`<line x1="${X(mon)}" x2="${X(mon)}" y1="${M.t}" y2="${M.t+ih}" stroke="#1A1A1A" stroke-width="1"/>`;
  const path=c=>XMON.map((_,i)=>`${i?"L":"M"}${X(i).toFixed(1)} ${Y(val(c,i)).toFixed(1)}`).join(" ");
  CATS.filter(c=>c!==cat).forEach(c=>{ g+=`<path d="${path(c)}" fill="none" stroke="#CFC9BF" stroke-width="1.3"/>`; });
  g+=`<path d="${path(cat)}" fill="none" stroke="#3860BE" stroke-width="2.6" stroke-linejoin="round"/>`;
  g+=`<circle cx="${X(mon)}" cy="${Y(val(cat,mon))}" r="4.5" fill="#CF4500"/>`;
  g+=`<text class="axl" x="${M.l+iw+8}" y="${Y(val(cat,n-1))+4}" fill="#3860BE">${cat}</text>`;
  XMON.forEach((mo,i)=>{ const rows=CATS.map(c=>[c,val(c,i)]).sort((a,b)=>b[1]-a[1]).map(([c,v])=>`${c===cat?"▸ ":""}${c}: ${fv(v)}`).join("\n");
    g+=`<rect x="${X(i)-iw/n/2}" y="${M.t}" width="${iw/n}" height="${ih}" fill="transparent" data-tip="${esc(monthLabel(mo)+"\n"+rows)}" data-x="xmon" data-v="${i}" style="cursor:pointer"/>`; });
  g+=`</svg>`;
  /* the chosen month, ranked */
  const ranked=CATS.map(c=>[c,val(c,mon),xEcoVal(c,m,mon-12)]).sort((a,b)=>b[1]-a[1]), rmax=ranked[0][1]||1;
  const bars=ranked.map(([c,v,prev])=>{ const ch=!share&&mon>=12&&prev>0?xEcoVal(c,m,mon)/prev-1:null;
    return `<button class="x-rank${c===cat?" on":""}" data-x="xcat" data-v="${c}"><span>${c}</span><i><b style="width:${(v/rmax*100).toFixed(1)}%"></b></i><em>${fv(v)}</em><small>${ch==null?"":(ch>=1?"×"+(ch+1).toFixed(1):sgn(ch))}</small></button>`; }).join("");
  /* the focus category in a few numbers */
  const ser=XMON.map((_,i)=>xEcoVal(cat,m,i)), pk=Math.max(...ser), pi=ser.indexOf(pk), last=ser[n-1];
  const top=XE.dir.filter(d=>d.c===cat).sort((a,b)=>b.pk-a.pk).slice(0,5);
  const lc=["sustained","gradual_decline","flash","never_adopted","other"], years=Object.keys(XE.life_by_year);
  const lifeBars=years.map(y=>{ const r=XE.life_by_year[y], t=lc.reduce((a,k)=>a+(r[k]||0),0);
    return `<div class="x-lyr"><span class="s-mono">${y}</span><div class="x-lbar">${lc.map(k=>r[k]?`<i style="width:${(r[k]/t*100).toFixed(2)}%;background:${XLIFE[k][1]}" data-tip="${esc(`${y} launches · ${XLIFE[k][0]}\n${r[k]} of ${t} DApps (${pct(r[k]/t)})`)}"></i>`:"").join("")}</div><em>${t}</em></div>`; }).join("");
  return `<main class="study s-wrap x-page">
    <h1 class="s-qtitle">The market, by <em class="o-word">category</em></h1>
    <p class="s-lede">Seven categories across ${n} months. Pick a measure and a category; click the chart or drag the slider to read any month.</p>
    <div class="x-controls">
      <div class="x-ctl"><span class="s-mono">Measure</span><span class="h-tog">${Object.entries(XMEAS).map(([k,[l]])=>`<button class="${k===m?"on":""}" data-x="xm" data-v="${k}" aria-pressed="${k===m}">${l}</button>`).join("")}</span></div>
      <div class="x-ctl"><span class="s-mono">Show as</span><span class="h-tog"><button class="${share?"":"on"}" data-x="xmode" data-v="abs">Count</button><button class="${share?"on":""}" data-x="xmode" data-v="share">Share of all</button></span></div>
    </div>
    <div class="x-chips">${CATS.map(c=>`<button class="pchip ${c===cat?"on":""}" data-x="xcat" data-v="${c}">${c}</button>`).join("")}</div>
    <figure class="x-fig"><div class="x-figtop"><span class="s-mono">${XMEAS[m][0]} each month · ${cat} in blue</span><span class="s-mono x-mon">${monthLabel(XMON[mon])}</span></div>${g}
      <input class="x-range" type="range" min="0" max="${n-1}" value="${mon}" data-xin="xmon" id="x-mon" aria-label="Month"></figure>
    <div class="x-two">
      <section><div class="s-sec x-sec"><h2>Every category in ${monthLabel(XMON[mon])}</h2></div><div class="x-ranks">${bars}</div>
        <p class="x-note">${share?"Share of the seven categories' total that month.":`${XMEAS[m][0]} that month; the small figure is the change from a year earlier.`} Click a row to follow that category.</p></section>
      <section><div class="s-sec x-sec"><h2>${cat} in short</h2></div>
        <div class="x-kpis"><div><b>${fmtN(last)}</b><span>${XMEAS[m][1]} in ${monthLabel(XMON[n-1])}</span></div><div><b>${fmtN(pk)}</b><span>at its peak, ${monthLabel(XMON[pi])}</span></div><div><b>${XE.dir.filter(d=>d.c===cat).length}</b><span>${cat} DApps in our data</span></div></div>
        <span class="s-mono x-sub2">Biggest ${cat} DApps by peak wallets</span>
        <ol class="x-top">${top.map(d=>`<li><button data-x="dapp" data-v="${d.k}"><b>${esc(d.n)}</b><span>${fmtN(d.pk)} at peak · ${monthLabel(d.pm)}</span><i>›</i></button></li>`).join("")}</ol>
        <button class="s-link x-blue" data-x="dirgo" data-v="${cat}">All ${cat} DApps ›</button></section>
    </div>
    <div class="s-sec"><h2>How DApps launched each year ended up</h2></div>
    <div class="x-life-key">${lc.map(k=>`<span><i style="background:${XLIFE[k][1]}"></i>${XLIFE[k][0]}</span>`).join("")}</div>
    <div class="x-lyrs">${lifeBars}</div>
    <p class="x-note">Each bar is every DApp launched that year, sorted by its whole history. Most never reach real use; few stay sustained. 2024 and 2025 launches have not had time to show a full shape.</p>
  </main>`; };
XACT.xm=t=>{ S.xm=t.dataset.v; xRe(); };
XACT.xmode=t=>{ S.xmode=t.dataset.v; xRe(); };
XACT.xcat=t=>{ S.xc=t.dataset.v; xRe(); };
XACT.xmon=t=>{ S.xmon=+t.dataset.v; xRe(); };
XACT.dirgo=t=>{ S.xcat=t.dataset.v; S.xq=""; S.xPage=0; go("dapps"); };

/* ---------- every DApp ---------- */
const XSORT = {pk:["Peak wallets",(a,b)=>b.pk-a.pk], new:["Newest first",(a,b)=>b.lm.localeCompare(a.lm)], old:["Oldest first",(a,b)=>a.lm.localeCompare(b.lm)],
  ma:["Months active",(a,b)=>b.ma-a.ma], p:["Model's chance",(a,b)=>(b.p??-1)-(a.p??-1)], n:["Name",(a,b)=>a.n.localeCompare(b.n)]};
const XPER = 40;
XVIEWS.dapps=function(){
  const q=(S.xq||"").trim().toLowerCase(), cat=S.xcat||"all", life=S.xlife||"all", out=S.xout||"all", sort=XSORT[S.xSort]?S.xSort:"pk";
  const rows=XE.dir.filter(d=>(cat==="all"||d.c===cat)&&(life==="all"||d.l===life)&&(out==="all"||(out==="s"?d.s===1:out==="n"?d.s===0:d.s==null))
    &&(!q||d.n.toLowerCase().includes(q)||(d.sc||"").toLowerCase().includes(q)||(d.sym||"").toLowerCase()===q)).sort(XSORT[sort][1]);
  const shown=rows.slice(0,XPER*((S.xPage||0)+1)), cnt=c=>XE.dir.filter(d=>d.c===c).length;
  const sel=(id,key,opts,cur)=>`<label class="x-sel"><span class="s-mono">${id}</span><select data-xsel="${key}">${opts.map(([v,l])=>`<option value="${v}"${v===cur?" selected":""}>${l}</option>`).join("")}</select></label>`;
  return `<main class="study s-wrap x-page">
    <h1 class="s-qtitle">Every DApp, <em class="o-word">searchable</em></h1>
    <p class="s-lede">All ${XE.dir.length} DApps with activity on chain. Search, filter and sort, then open any one for its full history, how it ended up, and what our model said about it at month 3.</p>
    <div class="x-dirbar"><input class="search x-search" type="search" id="x-q" data-xin="xq" data-xreset="xPage" placeholder="Search by name, type or token, e.g. Lido, Bridge, UNI" value="${esc(S.xq||"")}" aria-label="Search DApps" autocomplete="off">
      <div class="x-sels">${sel("Lifecycle","xlife",[["all","Any"],...Object.entries(XLIFE).map(([k,[l]])=>[k,l])],life)}${sel("A year later","xout",[["all","Any"],["s","Success"],["n","Not a success"],["x","Not judged"]],out)}${sel("Sort by","xSort",Object.entries(XSORT).map(([k,[l]])=>[k,l]),sort)}</div></div>
    <div class="x-chips"><button class="pchip ${cat==="all"?"on":""}" data-x="xdcat" data-v="all">All<em>${XE.dir.length}</em></button>${CATS.filter(cnt).map(c=>`<button class="pchip ${c===cat?"on":""}" data-x="xdcat" data-v="${c}">${c}<em>${cnt(c)}</em></button>`).join("")}</div>
    <p class="x-count"><b>${rows.length}</b> DApp${rows.length===1?"":"s"}${q?` matching “${esc(q)}”`:""} · sorted by ${XSORT[sort][0].toLowerCase()}</p>
    <div class="x-table" role="table" aria-label="DApps">
      <div class="x-tr x-th" role="row"><span role="columnheader">DApp</span><span role="columnheader">Launched</span><span role="columnheader">Monthly wallets, ${XMON[0].slice(0,4)} – ${XMON[XMON.length-1].slice(0,4)}</span><span role="columnheader">Peak</span><span role="columnheader">Lifecycle</span><span role="columnheader">A year later</span><span role="columnheader" data-tip="Model's chance at month 3&#10;The model's probability, from the first three months only, that the DApp is still a success a year after launch. For DApps launched 2021–2024 it was scored without seeing that year.">Model at month 3 ⓘ</span></div>
      ${shown.map(d=>`<button class="x-tr" role="row" data-x="dapp" data-v="${d.k}" aria-label="Open ${esc(d.n)}">
        <span class="x-nm" role="cell"><b>${esc(d.n)}</b><em>${d.c}${d.sc&&d.sc!==d.c?" · "+esc(d.sc):""}</em></span>
        <span role="cell" class="x-mono">${monthLabel(d.lm)}</span><span role="cell">${xSpark(d.k)}</span>
        <span role="cell" class="x-mono">${fmtN(d.pk)}</span><span role="cell">${xLifeDot(d.l)}</span><span role="cell">${xOutcome(d)}</span>
        <span role="cell">${d.p==null?`<span class="x-na">–</span>`:`<span class="x-pbar"><i><b style="width:${(d.p*100).toFixed(0)}%"></b></i><em>${pct(d.p)}</em></span>`}</span></button>`).join("")}
    </div>
    ${shown.length<rows.length?`<div class="x-more"><button class="x-outline" data-x="more">Show ${Math.min(XPER,rows.length-shown.length)} more</button><span class="s-mono">${shown.length} of ${rows.length}</span></div>`:rows.length?"":`<p class="x-note">No DApp matches. Try a shorter search or clear a filter.</p>`}
  </main>`; };
XACT.xdcat=t=>{ S.xcat=t.dataset.v; S.xPage=0; xRe(); };
XACT.more=()=>{ S.xPage=(S.xPage||0)+1; xRe(); };

/* one DApp: whole history, how it ended up, the model's call */
function xProfile(k){ const d=XDIR[k], s=xSeries(k); if(!d||!s) return "";
  const W=480, H=230, M={l:46,r:12,t:18,b:34}, iw=W-M.l-M.r, ih=H-M.t-M.b, n=s.w.length, mx=Math.max(...s.w,1);
  const X=i=>M.l+i/Math.max(1,n-1)*iw, Y=v=>M.t+ih-v/mx*ih, L=XLIFE[d.l]||XLIFE.other;
  const g0=XM.model.oof.find(x=>x.k===k), fut=XM.model.future.find(x=>x.k===k);
  let g=`<svg viewBox="0 0 ${W} ${H}" role="img" aria-label="${esc(d.n)}: monthly active wallets since launch">`;
  [0,.5,1].forEach(f=>{ g+=`<line x1="${M.l}" x2="${M.l+iw}" y1="${Y(mx*f)}" y2="${Y(mx*f)}" stroke="#E2DDD4"/><text class="ax" x="${M.l-6}" y="${Y(mx*f)+4}" text-anchor="end">${f?fmtN(mx*f):0}</text>`; });
  if(n>12){ g+=`<rect x="${X(10)}" y="${M.t}" width="${X(Math.min(12,n-1))-X(10)}" height="${ih}" fill="#ECE7E0"/><text class="ax" x="${(X(10)+X(Math.min(12,n-1)))/2}" y="${M.t+ih+28}" text-anchor="middle">judged</text>`; }
  if(g0){ const bar=Math.max(1000,.25*g0.pk); if(bar<=mx) g+=`<line x1="${M.l}" x2="${M.l+iw}" y1="${Y(bar)}" y2="${Y(bar)}" stroke="#1A1A1A" stroke-dasharray="4 4"/><text class="ax" x="${M.l+iw}" y="${Y(bar)-5}" text-anchor="end">success bar ${fmtN(bar)}</text>`; }
  const yrs=[...new Set(s.w.map((_,i)=>XMON[s.start+i].slice(0,4)))]; yrs.forEach(yr=>{ const i=s.w.findIndex((_,j)=>XMON[s.start+j]===yr+"-01"); if(i>=0) g+=`<text class="ax" x="${X(i)}" y="${M.t+ih+14}" text-anchor="middle">${yr}</text>`; });
  g+=`<polyline points="${s.w.map((v,i)=>`${X(i).toFixed(1)},${Y(v).toFixed(1)}`).join(" ")}" fill="none" stroke="${d.s===1?"#9C4A26":"#1A1A1A"}" stroke-width="2" stroke-linejoin="round"/>`;
  s.w.forEach((v,i)=>{ g+=`<rect x="${X(i)-iw/n/2}" y="${M.t}" width="${iw/n}" height="${ih}" fill="transparent" data-tip="${esc(`${monthLabel(XMON[s.start+i])} · month ${i}\n${comma(v)} active wallets\n${comma(s.tx[i]||0)} transactions`)}"/>`; });
  g+=`</svg>`;
  const call=(p,b)=>`${pct(p)} · <b>${b==="success"?"likely success":b==="fail"?"likely not":"not sure"}</b>`;
  let model="";
  if(g0) model=`<div class="x-pm"><span class="s-mono">What our model said</span><div class="x-pmr"><span>At month 3</span><em>${call(g0.p3,g0.b3)}</em></div><div class="x-pmr"><span>At month 6</span><em>${call(g0.p6,g0.b6)}</em></div>
    <p>${d.s===1?"It was a success":"It was not a success"}: ${comma(g0.m)} wallets a month in months 10–12, against a bar of ${comma(Math.max(1000,.25*g0.pk))}. The model scored it without seeing any DApp launched in ${g0.f}.</p></div>`;
  else if(fut) model=`<div class="x-pm"><span class="s-mono">What our model says now</span><div class="x-pmr"><span>At month 3</span><em>${call(fut.p3,fut.b3)}</em></div>${fut.p6!=null?`<div class="x-pmr"><span>At month 6</span><em>${call(fut.p6,fut.b6)}</em></div>`:""}
    <p>Launched ${monthLabel(fut.lm)}: too new to judge. Its first year ends in ${monthLabel(fut.lm).replace(/\d{4}$/,y=>+y+1)}.</p></div>`;
  else model=`<p class="x-note">The model only scores DApps launched 2021 or later with at least three months of activity, so it has no call for this one.</p>`;
  const inWalk=!!D.dapps[k];
  return `<h3>${esc(d.n)}</h3><span class="s-mono i-sub">${d.c}${d.sc&&d.sc!==d.c?" · "+esc(d.sc):""} · launched ${monthLabel(d.lm)}${d.sym?" · token "+esc(d.sym):""}</span>
    <div class="x-pf">${[[fmtN(d.pk),`peak wallets, ${monthLabel(d.pm)}`],[d.ma,"months active"],[d.nc??"–","contracts tracked"],[d.tvl?"$"+fmtN(d.tvl):"–","TVL today"]].map(([b,t])=>`<div><b>${b}</b><span>${t}</span></div>`).join("")}</div>
    <div class="x-pfl"><span class="x-life"><i style="background:${L[1]}"></i>${L[0]}</span>${xOutcome(d)}</div>
    <div class="x-pchart">${g}</div>${model}
    ${inWalk?`<div class="x-pact"><button class="w-go" data-walk="${k}">Walk ${esc(d.n)} →</button><button class="s-link x-blue" data-cmpwith="${k}">Compare ›</button></div>`:""}`; }
XACT.dapp=t=>openSheet(xProfile(t.dataset.v),"i-dapp");

/* ---------- the data tables ---------- */
XVIEWS.data=function(){ const T=XE.tables, V=XE.versions;
  const flow=[["DeFiLlama registry","protocols","Which DApps exist"],["Contract discovery","discovered_raw","Seeds, adapters, factories"],["Clean contract map","app_contracts","One owner per contract"],["Wallet activity","wallet_month (DuckDB)","AWS public Ethereum data"],["Monthly panel","dapp_panel","One row per DApp per month"],["Summaries","lifecycle · category · cohorts","What the site reads"]];
  return `<main class="study s-wrap x-page">
    <h1 class="s-qtitle">The data <em class="o-word">tables</em></h1>
    <p class="s-lede">Our pipeline turns a public list of DApps and Ethereum's full transaction history into ${T.length} tables. Here is how they connect, and what every column means.</p>
    <div class="s-sec"><h2>From a list of names to a monthly panel</h2></div>
    <ol class="x-flow">${flow.map(([t,c,l],i)=>`<li><span class="s-mono">${i+1}</span><b>${t}</b><code>${c}</code><p>${l}</p></li>`).join("")}</ol>
    <div class="s-sec"><h2>The ${T.length} tables</h2></div>
    <div class="x-tabs">${T.map(t=>`<div class="x-tab"><div class="x-tabh"><code>${t.t}</code><span class="s-mono">${comma(t.rows)} rows · ${t.cols.length} columns</span></div><p>${esc(t.desc)}</p>${t.grain?`<p class="x-grain">${esc(t.grain.charAt(0).toUpperCase()+t.grain.slice(1))}</p>`:""}<button class="s-link x-blue" data-x="tcols" data-v="${t.t}">Every column ›</button></div>`).join("")}</div>
    <div class="s-sec"><h2>Why we rebuilt the data</h2></div>
    <div class="x-two x-vers">${["v1","v2"].map(k=>`<section class="${k==="v2"?"x-now":""}"><span class="s-mono">${k==="v2"?"Used on this site":"First version, retired"}</span><b>${esc(V[k].title.replace(/^v\d — /,""))}</b><p>${esc(V[k].summary)}</p><ul>${V[k].limitations.map(l=>`<li>${esc(l)}</li>`).join("")}</ul></section>`).join("")}</div>
    <p class="x-note">The first version followed each DApp's token contract and missed most real use, which happens through routers, pools and vaults. The second follows the application's own contracts, about ${fmtN(T.find(t=>t.t==="app_contracts").rows)} of them.</p>
  </main>`; };
XACT.tcols=t=>{ const T=XE.tables.find(x=>x.t===t.dataset.v); if(!T) return;
  openSheet(`<h3>${T.t}</h3><span class="s-mono i-sub">${comma(T.rows)} rows${T.keys.length?" · key: "+T.keys.join(", "):""}</span><p>${esc(T.desc)}</p>
    <dl class="x-cols">${T.cols.map(([c,dsc],i)=>`<div><dt><code>${c}</code></dt><dd>${esc(dsc||"–")}${T.sample[0]&&T.sample[0][i]!=null?`<span class="x-eg">e.g. ${esc(String(T.sample[0][i]).slice(0,40))}</span>`:""}</dd></div>`).join("")}</dl>`,"i-cols"); };
