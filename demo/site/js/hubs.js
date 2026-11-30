/* =====================================================================
   Hubs and wayfinding. The site has eight places (Home, Explore, Questions,
   Model, Agents, Play, Method, About). Explore and Play are hub pages: a card for each
   page inside them. SITE is the one map behind the nav, the hubs, Home's
   "Find your way" and the Guide sheet, so they never disagree.
   ===================================================================== */
const XM = window.MORE;
const XVIEWS = {};            /* view name -> render function; app.js routes to these */
const XPARENT = {market:"explore", dapps:"explore", data:"explore", compare:"explore", versus:"play", game:"play", wall:"play"};
/* which nav item a view belongs to */
function xGroup(){ const v=S.view;
  if(v==="home") return "home";
  if(v==="qindex"||v==="qpage") return "questions";
  if(v==="explore"||XPARENT[v]==="explore"||v==="pick"||v==="book"||v==="card") return "explore";
  if(v==="play"||XPARENT[v]==="play") return "play";
  return v; }

const XI = {
  market:`<svg class="h-ico" viewBox="0 0 32 32" aria-hidden="true"><g fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round"><path d="M4 27h24"/><path d="M5 22l6-6 5 3 6-9 5 4"/></g></svg>`,
  dapps:`<svg class="h-ico" viewBox="0 0 32 32" aria-hidden="true"><g fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round"><rect x="4" y="5" width="24" height="22" rx="2"/><path d="M4 11h24M4 17h24M4 23h24M12 5v22"/></g></svg>`,
  compare:`<svg class="h-ico" viewBox="0 0 32 32" aria-hidden="true"><g fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round"><rect x="3" y="6" width="11" height="20" rx="2"/><rect x="18" y="6" width="11" height="20" rx="2"/><path d="M6 11.5h5M6 16h3M6 20.5h4.5M21 11.5h3M21 16h5M21 20.5h2.5"/></g></svg>`,
  neighbours:`<svg class="h-ico" viewBox="0 0 32 32" aria-hidden="true"><g fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round"><path d="M16 4v6M16 22v6M4 16h6M22 16h6"/><circle cx="16" cy="16" r="3.2"/></g><g fill="currentColor"><circle cx="8" cy="8" r="1.6"/><circle cx="25" cy="9" r="1.6"/><circle cx="9" cy="25" r="1.6"/><circle cx="24" cy="24" r="1.6"/></g></svg>`,
  walk:`<svg class="h-ico" viewBox="0 0 32 32" aria-hidden="true"><g fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round"><circle cx="6" cy="16" r="2.5"/><circle cx="16" cy="16" r="2.5"/><circle cx="26" cy="16" r="2.5"/><path d="M8.5 16h5M18.5 16h5"/></g></svg>`,
  data:`<svg class="h-ico" viewBox="0 0 32 32" aria-hidden="true"><g fill="none" stroke="currentColor" stroke-width="1.6"><ellipse cx="16" cy="8" rx="10" ry="3.5"/><path d="M6 8v16c0 2 4.5 3.5 10 3.5s10-1.5 10-3.5V8M6 16c0 2 4.5 3.5 10 3.5s10-1.5 10-3.5"/></g></svg>`,
  questions:`<svg class="h-ico" viewBox="0 0 32 32" aria-hidden="true"><g fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round"><path d="M10 8h16M10 13h16M10 18h16M10 23h12"/></g><g fill="currentColor"><circle cx="5.5" cy="8" r="1.4"/><circle cx="5.5" cy="13" r="1.4"/><circle cx="5.5" cy="18" r="1.4"/><circle cx="5.5" cy="23" r="1.4"/></g></svg>`,
  agents:`<svg class="h-ico" viewBox="0 0 32 32" aria-hidden="true"><g fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round"><rect x="7" y="10" width="18" height="14" rx="3"/><path d="M16 10V6M12 28v-4M20 28v-4M3 17h4M25 17h4"/></g><circle cx="12.5" cy="16.5" r="1.6" fill="currentColor"/><circle cx="19.5" cy="16.5" r="1.6" fill="#CF4500"/></svg>`,
  model:`<svg class="h-ico" viewBox="0 0 32 32" aria-hidden="true"><g fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round"><path d="M4 26h24"/><path d="M6 22 C 11 21, 13 12, 17 11" /><path d="M17 11 C 21 10, 24 8, 27 6" stroke-dasharray="2 3"/></g><circle cx="17" cy="11" r="2.2" fill="#CF4500"/></svg>`,
  versus:`<svg class="h-ico" viewBox="0 0 32 32" aria-hidden="true"><g fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round"><circle cx="9" cy="11" r="4"/><path d="M3 26c0-4 2.7-7 6-7s6 3 6 7"/><rect x="18" y="7" width="10" height="9" rx="2"/><path d="M21 11h.01M25 11h.01M20 26v-6h6v6"/></g></svg>`,
  game:`<svg class="h-ico" viewBox="0 0 32 32" aria-hidden="true"><g fill="currentColor"><circle cx="7" cy="22" r="1.6"/><circle cx="12" cy="12" r="1.6"/><circle cx="17" cy="24" r="1.6"/><circle cx="26" cy="20" r="1.6"/><circle cx="8" cy="7" r="1.6"/></g><circle cx="22" cy="10" r="2.2" fill="#CF4500"/><circle cx="22" cy="10" r="5.5" fill="none" stroke="#CF4500" stroke-width="1.6"/></svg>`,
  booth:`<svg class="h-ico" viewBox="0 0 32 32" aria-hidden="true"><g fill="none" stroke="currentColor" stroke-width="1.6" stroke-linejoin="round"><rect x="4" y="9" width="14" height="9" rx="1.5" transform="rotate(-6 11 13)"/><rect x="14" y="15" width="14" height="9" rx="1.5" transform="rotate(5 21 19)"/></g></svg>`,
};

const NBR='data-go="pick" data-tab="enter" data-start-diag="1"';
function xSite(){ const nD=XM.explore.dir.length, nG=XM.model.oof.length;
  return [
  {g:"explore", name:"Explore", step:"Look", go:'data-x="go" data-v="explore"', line:"The raw material: the market, every DApp, and the tables behind them.", items:[
    ["market","The market by category","Wallets, transactions, gas and launches for each category, month by month.",'data-x="go" data-v="market"'],
    ["dapps",`All ${nD} DApps`,"Search and sort every DApp; open one for its whole history and the model's call.",'data-x="go" data-v="dapps"'],
    ["compare","Compare","Line up to three DApps side by side, question by question.",'data-go="compare"'],
    ["neighbours","Neighbours","Place your own numbers and see which DApps looked like yours.",NBR],
    ["walk","Walk one DApp","Follow one DApp step by step to a summary card.",'data-go="pick" data-tab="pick"'],
    ["data","The data tables","The ten tables our pipeline writes, and what every column means.",'data-x="go" data-v="data"'],
    ...(S.hasApi?[["dapps","Dataset explorer","Query the raw tables and compare the two data versions, v1 and v2, side by side.",'data-x="href" data-v="/explorer/"'],
      ["data","API documentation","Every data and model endpoint this dashboard serves, with live examples.",'data-x="href" data-v="/docs"']]:[])]},
  {g:"questions", name:"Questions", step:"Understand", go:'data-go="qindex"', line:"Six research questions, each answered for the era you pick.", items:
    SQ.map(x=>["questions",`${x.q.toUpperCase()} · ${x.tag}`,x.ask,`data-sq="${x.q}"`])},
  {g:"model", name:"Model", step:"Predict", go:'data-x="go" data-v="model"', line:"How we tell, from month 3, whether a DApp will still be a success a year after launch.", items:[
    ["model","The task","What the model sees, and what it has to call.",'data-x="go" data-v="model" data-a="task"'],
    ["model","Seven steps to the final model","Every model family we tried, and what each step added.",'data-x="go" data-v="model" data-a="journey"'],
    ["model","When it says “not sure”","Move the confidence bands yourself and watch accuracy change.",'data-x="go" data-v="model" data-a="bands"'],
    ["model","The 2025 launches","DApps too new to judge, scored by the model today.",'data-x="go" data-v="model" data-a="future"']]},
  {g:"play", name:"Play", step:"Test yourself", go:'data-x="go" data-v="play"', line:"Games built on the same data and the same model.", items:[
    ["versus","You vs the model",`Ten real DApps, names hidden. Call each one, then see what the model said.`,'data-x="go" data-v="versus"'],
    ["game","Spot the winners","Read two early numbers per dot and pick the DApps that lasted.",'data-go="game"'],
    ["booth","Today at the booth","Cards saved and top scores on this screen today.",'data-go="wall"']]},
  {g:"agents", name:"Agents", step:"Beyond DApps", go:'data-x="go" data-v="agents"', line:"The same idea of success applied to ERC-8004 AI agents: which ones are really used?", items:[
    ["agents","Registered is not used","From 107k registrations to the agents anyone uses.",'data-x="go" data-v="agents" data-a="funnel"'],
    ["agents","Filtering fake use","The rules that drop rating rings, bots and wallet farms.",'data-x="go" data-v="agents" data-a="fake"'],
    ["agents","Who succeeded","The agents with sustained, paid use.",'data-x="go" data-v="agents" data-a="who"'],
    ["agents","Can day 30 tell?","The model on unseen months, and agents to watch.",'data-x="go" data-v="agents" data-a="predict"']]},
  {g:"method", name:"Method", step:"Check", go:'data-go="method"', line:"How success is measured, the signals we read, and how the data was narrowed.", items:[
    ["model","What counts as success","The rule, walked through on one example DApp.",'data-x="go" data-v="method" data-t="success"'],
    ["model","What we look at","The 33 early signals, in six groups.",'data-x="go" data-v="method" data-t="signals"'],
    ["data","The data behind it","How 1,816 listed DApps became the ones we could judge.",'data-x="go" data-v="method" data-t="data"']]},
  {g:"about", name:"About", step:"Who", go:'data-go="about"', line:"Team, course and data sources.", items:[]}];
}

/* the Guide sheet: every page on the site, grouped the way the nav is */
function xGuide(){ const here=xGroup();
  return `<h3>Site guide</h3><span class="s-mono i-sub">Every page, and what it is for</span>
    <p class="x-gintro">New here? A good route: the market chart on Home, then the six questions, then try to beat the model.</p>
    ${xSite().map(s=>`<div class="x-gsec${s.g===here?" here":""}"><div class="x-ghead"><button class="x-gname" ${s.go}>${s.name} <i>›</i></button>${s.g===here?`<span class="s-mono">You are here</span>`:""}</div><p>${s.line}</p>
      ${s.items.length?`<ul>${s.items.map(([,t,l,a])=>`<li><button ${a}><b>${t}</b><span>${l}</span></button></li>`).join("")}</ul>`:""}</div>`).join("")}`; }

/* a hub page: title, lede, a card per page inside it */
function xCards(items,cls=""){ return `<div class="h-more x-hub ${cls}">${items.map(([ic,t,l,a])=>`<div class="h-way">${XI[ic]||""}<b>${t}</b><p>${l}</p><button class="h-arrow" ${a} aria-label="Open ${esc(t)}">→</button></div>`).join("")}</div>`; }
XVIEWS.explore=function(){ const s=xSite()[0], E=XM.explore, nD=E.dir.length;
  const fact=(b,t)=>`<div class="x-hfact"><b>${b}</b><span>${t}</span></div>`;
  return `<main class="study s-wrap x-page">
    <h1 class="s-qtitle">Explore the <em class="o-word">data</em></h1>
    <p class="s-lede">Every chart on this site starts from the same place: each DApp's monthly activity on Ethereum mainnet, ${monthLabel(E.months[0])} – ${monthLabel(E.months[E.months.length-1])}. Pick a way in.</p>
    <div class="x-hfacts">${fact(comma(nD),"DApps with on-chain activity")}${fact(E.months.length,"months of data")}${fact(comma(E.tables.reduce((t,x)=>t+x.rows,0)),"rows across ten tables")}${fact(CATS.length,"categories")}</div>
    <div class="s-sec"><h2>Start with the big picture</h2></div>${xCards(s.items.slice(0,3))}
    <div class="s-sec"><h2>Go deeper</h2></div>${xCards(s.items.slice(3,6))}
    ${S.hasApi?`<div class="s-sec"><h2>For analysts</h2></div>${xCards(s.items.slice(6))}`:""}
  </main>`; };
XVIEWS.play=function(){ const s=xSite()[3], ev=XM.model.eval["6"][0];
  return `<main class="study s-wrap x-page">
    <h1 class="s-qtitle">Test your <em class="o-word">instinct</em></h1>
    <p class="s-lede">Two games on real DApps. Neither shows names until the end, so you read the numbers, not the brands.</p>
    <div class="x-feature"><div class="x-fart">${xVsArt()}</div><div class="x-ftxt"><span class="s-mono">New · against our model</span><b>You vs the model</b>
      <p>Ten real DApps with names hidden. See their first three months, then call it: still a success a year later, or not? You can wait for month 6, but a later call scores less. The model plays by the same rules, and at month 6 it is right ${pct(ev["accuracy_at_0.5"])} of the time.</p>
      <button class="g-startbtn" data-x="go" data-v="versus">Play you vs the model →</button></div></div>
    <div class="s-sec"><h2>More to play</h2></div>${xCards(s.items.slice(1))}
  </main>`; };

/* Home: the site map as four steps, right under the hero */
function xHomeGuide(){ const S4=xSite().slice(0,4);
  const sub=s=>s.g==="questions"?s.items.slice(0,3):s.g==="explore"?[s.items[0],s.items[1],s.items[3]]:s.items.slice(0,3);
  return `<div class="s-sec"><h2>Find your way</h2><button class="fold-ic x-guidelink" data-x="guide"><span>Full site guide</span><i>›</i></button></div>
    <div class="x-ways">${S4.map((s,i)=>`<div class="x-way"><span class="s-mono">${i+1} · ${s.step}</span>${XI[s.g==="explore"?"market":s.g==="play"?"versus":s.g]}<b>${s.name}</b><p>${s.line}</p>
      <ul>${sub(s).map(([,t,,a])=>`<li><button class="s-link x-sub" ${a}>${t.replace(/^Q(\d) · /,"Q$1 ")} ›</button></li>`).join("")}</ul>
      <button class="h-arrow x-wayarrow" ${s.go} aria-label="Open ${s.name}">→</button></div>`).join("")}</div>`; }
/* Home: one invitation to the model game */
function xHomeVs(){ const ev3=XM.model.eval["3"][0], ev6=XM.model.eval["6"][0];
  return `<div class="s-sec"><h2>Can you beat our model?</h2><button class="fold-ic" data-x="go" data-v="model"><span>How it works</span><i>›</i></button></div>
    <div class="x-feature x-feature-home"><div class="x-fart">${xVsArt()}</div><div class="x-ftxt">
      <div class="x-hfacts x-hfacts-in">${[[pct(ev3["accuracy_at_0.5"]),"right at month 3"],[pct(ev6["accuracy_at_0.5"]),"right at month 6"],[comma(XM.model.oof.length),"DApps it was tested on, year by year"]].map(([b,t])=>`<div class="x-hfact"><b>${b}</b><span>${t}</span></div>`).join("")}</div>
      <p>Our model reads a DApp's first months and calls whether it will still be a success a year after launch. Try the same calls on ten real DApps, names hidden.</p>
      <button class="g-startbtn" data-x="go" data-v="versus">Play you vs the model →</button></div></div>`; }
/* a small illustration: a person and the model, the same curve between them */
function xVsArt(){ return `<svg viewBox="0 0 380 200" aria-hidden="true"><line x1="20" y1="170" x2="360" y2="170" stroke="#1A1A1A"/>
  <rect x="235" y="20" width="110" height="150" fill="#ECE7E0"/><text x="290" y="38" text-anchor="middle" style="font:500 10px 'JetBrains Mono',monospace;fill:#6F6B64;letter-spacing:.1em">MONTHS 10–12</text>
  <line x1="20" y1="118" x2="360" y2="118" stroke="#1A1A1A" stroke-dasharray="5 4"/>
  <path d="M24 166 L60 120 L96 70" fill="none" stroke="#1A1A1A" stroke-width="2.5" stroke-linecap="round" stroke-linejoin="round"/>
  <path d="M96 70 C 140 60, 170 96, 210 92 S 280 80, 345 74" fill="none" stroke="#9C4A26" stroke-width="2.5" stroke-dasharray="3 6" stroke-linecap="round"/>
  <path d="M96 70 C 140 86, 180 140, 230 150 S 300 160, 345 162" fill="none" stroke="#A39E95" stroke-width="2.5" stroke-dasharray="3 6" stroke-linecap="round"/>
  <circle cx="96" cy="70" r="6" fill="#CF4500"/><text x="345" y="66" text-anchor="end" style="font:500 12px 'Plus Jakarta Sans';fill:#9C4A26">lasts?</text><text x="345" y="186" text-anchor="end" style="font:500 12px 'Plus Jakarta Sans';fill:#6F6B64">fades?</text></svg>`; }

/* ---------- clicks, typing and selects for the new pages (data-x="…") ---------- */
const XACT = {};
XACT.go=t=>{ const v=t.dataset.v, a=t.dataset.a, tab=t.dataset.t;
  if(v==="method"){ S.from=S.view; S.mtab=tab||"success"; S.view="method"; render(); window.scrollTo(0,0); return; }
  go(v); if(a){ const el=document.getElementById("x-a-"+a); if(el) el.scrollIntoView({behavior:CALM()?"auto":"smooth",block:"start"}); } };
XACT.guide=()=>openSheet(xGuide(),"i-guide");
XACT.href=t=>{ location.href=t.dataset.v; };
/* the analyst tools (dataset explorer, API docs) exist only when the site is served by the backend, not on the static deploy */
fetch("/api/health").then(r=>r.ok?r.json():null).then(j=>{ if(j&&j.status==="ok"){ S.hasApi=true; if(S.view==="explore") xRe(); } }).catch(()=>{});
function xRe(){ const y=window.scrollY; render(); window.scrollTo(0,y); }
document.addEventListener("click",e=>{ const t=e.target.closest("[data-x]"); if(!t) return; const f=XACT[t.dataset.x]; if(f){ e.preventDefault(); f(t,e); } });
document.addEventListener("input",e=>{ const t=e.target; if(!t.dataset||!t.dataset.xin) return;
  S[t.dataset.xin]=t.type==="range"?+t.value:t.value; if(t.dataset.xreset) S[t.dataset.xreset]=0;
  const id=t.id, pos=t.selectionStart; xRe(); const n=id&&document.getElementById(id); if(n){ n.focus(); if(n.type==="search"||n.type==="text") n.setSelectionRange(pos,pos); } });
document.addEventListener("change",e=>{ const t=e.target; if(!t.dataset||!t.dataset.xsel) return; S[t.dataset.xsel]=t.value; S.xPage=0; xRe(); });
