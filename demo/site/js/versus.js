/* =====================================================================
   You vs the model. Ten real DApps (names hidden), drawn from the model's
   honest out-of-fold set: 4 that were a success, 6 that were not.
   Each round: see months 0–2 and call it, or wait for months 3–5 and call
   then. A month-3 call that is right scores 100, a month-6 call 60, a wrong
   call 0. The model plays the same rules: it calls at month 3 when its band
   is confident, otherwise waits and calls at month 6 (its band, else 50%).
   ===================================================================== */
const VS_N = 10, VS_WIN = 4, VS_KEY = "dapp-versus-board";
const VS_SIG = [
  ["last_wallets","Wallets last month",v=>fmtN(v),"Active wallets in the latest month it has shown you."],
  ["early_retention","Users who came back",v=>pct(v),"Of one month's wallets, the share that came back the next month (average so far)."],
  ["early_new_wallet_share","New wallets",v=>pct(v),"Share of each month's wallets that were using it for the first time."],
  ["early_tx_per_wallet","Transactions per wallet",v=>v==null?"–":v.toFixed(1),"How many transactions a typical wallet made each month."],
  ["early_whale_share","Top-10 wallets' share",v=>pct(v),"Share of activity from its ten biggest wallets: high means a few whales carry it."],
  ["has_token","Has its own token",v=>v?"Yes":"No","Whether the DApp has its own token."]];
function vsShuffle(a){ for(let i=a.length-1;i>0;i--){ const j=Math.floor(Math.random()*(i+1)); [a[i],a[j]]=[a[j],a[i]]; } return a; }
function vsModelCall(g){ if(g.b3!=="unsure") return {at:3, say:g.b3==="success"}; return {at:6, say:g.b6==="unsure"?g.p6>=.5:g.b6==="success"}; }
const vsPts = (at,right)=>right?(at===3?100:60):0;
function vsStart(){ const P=XMD.oof.filter(g=>g.w.length>=13), win=vsShuffle(P.filter(g=>g.y)).slice(0,VS_WIN), lose=vsShuffle(P.filter(g=>!g.y)).slice(0,VS_N-VS_WIN);
  S.vs={deck:vsShuffle(win.concat(lose)).map(g=>g.k), i:0, at:3, phase:"call", res:[], saved:null}; }
function vsBoard(){ try{ return JSON.parse(localStorage.getItem(VS_KEY)||"[]"); }catch(_){ return []; } }

function vsChart(g,shown,reveal){ const ph=PHONE(), W=ph?560:980, H=ph?360:330, M={l:ph?54:62,r:ph?20:30,t:24,b:44}, iw=W-M.l-M.r, ih=H-M.t-M.b;
  const vis=reveal?g.w:g.w.slice(0,shown), bar=Math.max(1000,.25*g.pk), mx=Math.max(...vis,reveal?bar:0,1)*1.12;
  const X=i=>M.l+(i+.5)/13*iw, Y=v=>M.t+ih-v/mx*ih;
  let s=`<svg viewBox="0 0 ${W} ${H}" role="img" aria-label="Monthly active wallets, month 0 to 12">`;
  for(let k=0;k<=4;k++){ const v=mx*k/4; s+=`<line x1="${M.l}" x2="${M.l+iw}" y1="${Y(v)}" y2="${Y(v)}" stroke="#E2DDD4"/><text class="ax" x="${M.l-8}" y="${Y(v)+4}" text-anchor="end">${k?fmtN(v):0}</text>`; }
  s+=`<rect x="${M.l+10/13*iw}" y="${M.t}" width="${3/13*iw}" height="${ih}" fill="${reveal?"#ECE7E0":"#EFECE6"}"/><text class="ax" x="${M.l+11.5/13*iw}" y="${M.t+16}" text-anchor="middle">${reveal?"judged":"judged here"}</text>`;
  if(!reveal){ s+=`<rect x="${X(shown-.5)}" y="${M.t}" width="${X(9.5)-X(shown-.5)}" height="${ih}" fill="url(#vs-hatch)"/><text x="${(X(shown-.5)+X(9.5))/2}" y="${M.t+ih/2}" text-anchor="middle" style="font:400 ${ph?40:56}px Newsreader,Georgia,serif;fill:#BDB7AC">?</text>`; }
  for(let i=0;i<13;i++) s+=`<text class="ax" x="${X(i)}" y="${M.t+ih+20}" text-anchor="middle">${i===0?(ph?"L":"Launch"):(ph&&i%2?"":"M"+i)}</text>`;
  if(reveal) s+=`<line x1="${M.l}" x2="${M.l+iw}" y1="${Y(bar)}" y2="${Y(bar)}" stroke="#1A1A1A" stroke-dasharray="5 4"/><text class="axl" x="${M.l+6}" y="${Y(bar)-7}" fill="#1A1A1A">success bar · ${comma(bar)} wallets</text>`;
  const pts=vis.map((v,i)=>`${X(i).toFixed(1)},${Y(v).toFixed(1)}`);
  if(reveal){ s+=`<polyline class="vs-rest" points="${pts.slice(shown-1).join(" ")}" fill="none" stroke="${g.y?"#9C4A26":"#8E8A82"}" stroke-width="2.5" stroke-linejoin="round"/>`; }
  s+=`<polyline points="${pts.slice(0,shown).join(" ")}" fill="none" stroke="#1A1A1A" stroke-width="2.8" stroke-linejoin="round"/>`;
  vis.forEach((v,i)=>{ s+=`<circle cx="${X(i)}" cy="${Y(v)}" r="${i<shown?4.5:3.5}" fill="${i<shown?"#1A1A1A":g.y?"#9C4A26":"#8E8A82"}" data-tip="${esc(`${i===0?"Launch month":"Month "+i}\n${comma(v)} active wallets`)}"/>`; });
  if(reveal) s+=`<text class="axl" x="${M.l+iw}" y="${Math.max(M.t+34,Y(g.m)-9)}" text-anchor="end" fill="${g.y?"#9C4A26":"#5A5650"}">months 10–12: ${comma(g.m)} a month</text>`;
  s+=`<defs><pattern id="vs-hatch" width="8" height="8" patternUnits="userSpaceOnUse" patternTransform="rotate(45)"><line x1="0" y1="0" x2="0" y2="8" stroke="#E2DDD4" stroke-width="2"/></pattern></defs>`;
  return s+`</svg>`; }

XVIEWS.versus=function(){ const V=S.vs;
  if(!V){ const ev3=XMD.eval["3"][0], ev6=XMD.eval["6"][0], best=vsBoard().sort((a,b)=>b.you-a.you)[0];
    return `<main class="study s-wrap x-page">
      <h1 class="s-qtitle">Can you beat the <em class="o-word">model</em>?</h1>
      <p class="s-lede">Ten real Ethereum DApps, names hidden. You see how each one started. Call it: a year after launch, will it still be a success? Our model makes the same calls from the same data.</p>
      <div class="x-feature"><div class="x-fart">${xVsArt()}</div><div class="x-ftxt"><span class="s-mono">How it works</span>
        <ol class="vs-rules"><li><b>See the first three months</b> of a DApp's wallets and a few early signals.</li>
          <li><b>Call it now</b> (100 points if right) <b>or wait</b> to see months 3–5 (60 points if right). Wrong calls score 0.</li>
          <li><b>The model plays too.</b> It calls at month 3 only when it is confident (right ${pct(ev3["accuracy_at_0.5"])} of the time overall), otherwise it waits for month 6 (${pct(ev6["accuracy_at_0.5"])}).</li></ol>
        <p class="vs-small">Four of the ten were a success, more than the one in six you would meet by chance, so “fail” every time will not win. The model's predictions here were all made without seeing the DApp's launch year.</p>
        <button class="g-startbtn" data-x="vsgo">Start: DApp 1 of ${VS_N} →</button>${best?`<p class="vs-small">Your best on this screen: ${best.you} points against the model's ${best.model}.</p>`:""}</div></div>
    </main>`; }
  if(V.phase==="done") return vsFinish();
  const g=XMD.oof.find(x=>x.k===V.deck[V.i]), reveal=V.phase==="reveal", shown=reveal?(V.res[V.i].at===3?3:6):V.at===3?3:6;
  const you=V.res.reduce((t,r)=>t+r.you,0), mod=V.res.reduce((t,r)=>t+r.mod,0), sig=shown===6&&Object.keys(g.s6||{}).length?g.s6:g.s3;
  const strip=V.deck.map((_,i)=>{ const r=V.res[i]; return `<span class="vs-seg ${i===V.i?"now":r?(r.you>0?"ok":"no"):""}" title="DApp ${i+1}"></span>`; }).join("");
  const era=periodOf(g.lm);
  let panel;
  if(!reveal){ panel=`<div class="vs-call"><span class="s-mono">Your call at month ${shown}</span><p>A year after launch, will it still be a success?</p>
      <div class="vs-btns"><button class="vs-btn vs-yes" data-x="vscall" data-v="1">It will last</button><button class="vs-btn vs-no" data-x="vscall" data-v="0">It will fade</button></div>
      ${shown===3?`<button class="vs-wait" data-x="vswait">Wait and see months 3–5 <em>right then scores 60</em></button>`:`<p class="vs-small">No more waiting: call it now for 60 points.</p>`}</div>`; }
  else { const r=V.res[V.i], mc=vsModelCall(g), word=b=>b?"It will last":"It will fade";
    panel=`<div class="vs-reveal ${g.y?"win":"miss"}"><span class="s-mono">It was</span><b class="vs-name">${esc(g.n)}</b><span class="m-tag ${g.y?"x-ok":""}">${g.y?"Success":"Not a success"}</span>
      <p>${g.y?`It held ${comma(g.m)} wallets a month in months 10–12, above its bar of ${comma(Math.max(1000,.25*g.pk))}.`:`In months 10–12 it averaged ${comma(g.m)} wallets a month, below its bar of ${comma(Math.max(1000,.25*g.pk))}.`}</p>
      <div class="vs-vs"><div class="${r.you>0?"ok":"no"}"><span class="s-mono">You · month ${r.at}</span><b>${word(r.say)}</b><em>${r.you>0?"+"+r.you:"0"}</em></div>
        <div class="${r.mod>0?"ok":"no"}"><span class="s-mono">Model · month ${mc.at}</span><b>${word(mc.say)}</b><em>${r.mod>0?"+"+r.mod:"0"}</em>
        <small>${mc.at===3?`${pct(g.p3)} at month 3: confident, so it called.`:`${pct(g.p3)} at month 3: not sure, so it waited. ${pct(g.p6)} at month 6.`}</small></div></div>
      <button class="s-cardbtn vs-next" data-x="vsnext">${V.i<VS_N-1?`DApp ${V.i+2} of ${VS_N} →`:"See the final score →"}</button></div>`; }
  return `<main class="study s-wrap x-page vs-page">
    <div class="vs-top"><div class="vs-strip" aria-label="DApp ${V.i+1} of ${VS_N}">${strip}</div>
      <div class="vs-score"><span>You <b>${you}</b></span><span>Model <b>${mod}</b></span><button class="g-quit" data-x="vsquit" aria-label="Quit the game" title="Quit the game"><svg viewBox="0 0 16 16" aria-hidden="true"><path d="M4 4l8 8M12 4l-8 8" stroke="#CF4500" stroke-width="1.8" stroke-linecap="round"/></svg></button></div></div>
    <h1 class="s-qtitle vs-title">${reveal?esc(g.n):`Mystery DApp ${V.i+1}`}</h1>
    <p class="vs-meta"><span class="s-mono">${g.c} · launched ${monthLabel(g.lm)} · ${PERIOD_IN[era]}</span></p>
    <div class="vs-grid"><figure class="x-fig vs-fig"><div class="x-figtop"><span class="s-mono">Monthly active wallets</span><span class="s-mono">${reveal?"the whole first year":`months 0–${shown-1} shown`}</span></div>${vsChart(g,shown,reveal)}</figure>${panel}</div>
    <div class="s-sec"><h2>Early signals at month ${shown}</h2></div>
    <div class="vs-sigs">${VS_SIG.map(([k,l,f,tip])=>`<div class="vs-sig"><span class="s-mono">${l}</span><b>${sig[k]==null?"–":f(sig[k])}</b><p>${tip}</p></div>`).join("")}</div>
  </main>`; };
function vsFinish(){ const V=S.vs, you=V.res.reduce((t,r)=>t+r.you,0), mod=V.res.reduce((t,r)=>t+r.mod,0), yr=V.res.filter(r=>r.you>0).length, mr=V.res.filter(r=>r.mod>0).length;
  if(!V.saved){ V.saved=1; try{ localStorage.setItem(VS_KEY,JSON.stringify(vsBoard().concat({you,model:mod,at:new Date().toISOString().slice(0,10)}).slice(-50))); }catch(_){} }
  const head=you>mod?`You beat the model by <em class="o-word">${you-mod}</em> points`:you===mod?`A <em class="o-word">tie</em> with the model`:`The model won by <em class="o-word">${mod-you}</em> points`;
  const word=b=>b?"Last":"Fade";
  return `<main class="study s-wrap x-page">
    <h1 class="s-qtitle">${head}</h1>
    <p class="s-lede">You were right on ${yr} of ${VS_N} DApps, the model on ${mr}. Here is every call, with what really happened.</p>
    <div class="x-kpis x-kpis4"><div class="hl"><b>${you}</b><span>your points</span></div><div><b>${mod}</b><span>the model's points</span></div><div><b>${V.res.filter(r=>r.at===3).length}</b><span>calls you made at month 3</span></div><div><b>${V.res.filter((r,i)=>vsModelCall(XMD.oof.find(x=>x.k===V.deck[i])).at===3).length}</b><span>calls the model made at month 3</span></div></div>
    <div class="x-table vs-table" role="table" aria-label="Every call"><div class="x-tr x-th" role="row"><span>DApp</span><span>What happened</span><span>You</span><span>Model</span></div>
      ${V.deck.map((k,i)=>{ const g=XMD.oof.find(x=>x.k===k), r=V.res[i], mc=vsModelCall(g);
        return `<button class="x-tr" role="row" data-x="dapp" data-v="${k}"${XDIR[k]?"":" disabled"}><span class="x-nm"><b>${esc(g.n)}</b><em>${g.c} · ${monthLabel(g.lm)}</em></span><span>${g.y?`<span class="m-tag x-ok">Success</span>`:`<span class="x-no">Not a success</span>`}</span>
          <span class="vs-c ${r.you>0?"ok":"no"}">${word(r.say)} · M${r.at} <b>${r.you?"+"+r.you:"0"}</b></span><span class="vs-c ${r.mod>0?"ok":"no"}">${word(mc.say)} · M${mc.at} <b>${r.mod?"+"+r.mod:"0"}</b></span></button>`; }).join("")}</div>
    <div class="vs-end"><button class="g-startbtn" data-x="vsgo">Play again with ten new DApps →</button><button class="s-link x-blue" data-x="go" data-v="model" data-a="bands">How the model decides when to call ›</button></div>
  </main>`; }
XACT.vsgo=()=>{ vsStart(); go("versus"); };
XACT.vsquit=()=>{ S.vs=null; go("versus"); };
XACT.vswait=()=>{ S.vs.at=6; xRe(); };
XACT.vscall=t=>{ const V=S.vs, g=XMD.oof.find(x=>x.k===V.deck[V.i]), say=t.dataset.v==="1", mc=vsModelCall(g);
  V.res[V.i]={at:V.at, say, you:vsPts(V.at,say===!!g.y), mod:vsPts(mc.at,mc.say===!!g.y)}; V.phase="reveal"; xRe();
  if(!CALM()) document.querySelectorAll(".vs-rest").forEach(p=>{ const L=p.getTotalLength(); p.style.strokeDasharray=L; p.animate([{strokeDashoffset:L},{strokeDashoffset:0}],{duration:900,easing:"cubic-bezier(.3,.6,.2,1)",fill:"forwards"}); }); };
XACT.vsnext=()=>{ const V=S.vs; if(V.i>=VS_N-1){ V.phase="done"; } else { V.i++; V.at=3; V.phase="call"; } go("versus"); };
