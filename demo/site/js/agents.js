/* =====================================================================
   Agents: which ERC-8004 AI agents really get used. A separate study on
   the same idea as the DApp model (erc8004_success/, data_agents.js).
   ===================================================================== */
const AG = window.AGENTS;
const AG_CHAIN = {base:"Base", eth:"Ethereum"};
const AG_TIER = {3:["Sustained","x-bs"], 4:["Breakout","x-bs ag-brk"]};
const AG_FLAG = {
  template:["Automated writers","10+ records that are all the same score and tags. Includes ~390k identical “miner-vouch” records to one agent."],
  bulk:["Bulk raters","Rated 50 or more agents: liveness monitors and scorecard bots."],
  ring:["Rating rings","Agent owners rating each other's agents, e.g. ~20 agents registered within 30 minutes."],
  burst:["Bursts","Ten or more one-time wallets landing on one agent within a day."],
  cohort:["Wallet farms","Wallets that first appeared together and spread ratings over the same fleet."],
  lockstep:["Lockstep raters","Wallets that rate the same set of agents, in step."],
  own_operator:["Self-review","A sibling wallet of the agent's own operator."],
  revoked:["Revoked","Withdrawn by the reviewer."]};
const AG_STAGE = {"registered":"Registered", "has URI":"Points to a file", "valid JSON file":"File is valid JSON",
  "declares a service":"Declares a service", "MCP/A2A answers today":"MCP or A2A answers today", "any genuine counterparty (ever in data)":"Has a genuine user"};
const agPct = x => x==null ? "–" : x<.01 ? (x*100).toFixed(2)+"%" : x<.1 ? (x*100).toFixed(1)+"%" : pct(x);
const agName = (n,ch,id) => n ? esc(n) : `<span class="x-na">Unnamed #${id}</span>`;

function agFunnelFig(ch){ const F=AG.funnel[ch], ph=PHONE(), W=ph?560:980, l=ph?170:250, r=ph?90:130, iw=W-l-r, bh=26, gap=16, H=F.length*(bh+gap)+24, mx=F[0][1];
  const X=v=>Math.max(2,v/mx*iw);
  let g=`<svg viewBox="0 0 ${W} ${H}" role="img" aria-label="From registration to real use, ${ch==="all"?"both chains":AG_CHAIN[ch]}">`;
  F.forEach(([st,a,rp,op],i)=>{ const y=8+i*(bh+gap), last=i===F.length-1;
    g+=`<text x="0" y="${y+bh/2+5}" style="font:500 ${ph?12.5:14}px 'Plus Jakarta Sans';fill:#1A1A1A">${esc(AG_STAGE[st]||st)}</text>`;
    g+=`<rect x="${l}" y="${y}" width="${X(a)}" height="${bh}" fill="${last?"#CF4500":"#1A1A1A"}" fill-opacity="${last?1:.82}" data-tip="${esc(`${AG_STAGE[st]||st}\n${comma(a)} agents\n${comma(rp)} after merging copies\n${comma(op)} operators`)}"/>`;
    g+=`<text x="${l+X(a)+8}" y="${y+bh/2+5}" class="axl" fill="#1A1A1A">${comma(a)}</text>`;
    if(!ph) g+=`<text x="${W}" y="${y+bh/2+5}" class="ax" text-anchor="end">${comma(op)} ops</text>`; });
  return g+`</svg>`; }

function agTimeFig(){ const ph=PHONE(), W=ph?560:980, H=ph?200:170, l=ph?130:180, r=20, iw=W-l-r, X=d=>l+d/200*iw;
  let g=`<svg viewBox="0 0 ${W} ${H}" role="img" aria-label="What the model sees and what it must call, in days after registration">`;
  for(let d=0;d<=200;d+=30) g+=`<line x1="${X(d)}" x2="${X(d)}" y1="8" y2="${H-34}" stroke="#EBE7E0"/><text class="ax" x="${X(d)}" y="${H-14}" text-anchor="middle">${d===0?"Reg.":"d"+d}</text>`;
  g+=`<text x="0" y="28" style="font:500 14px 'Plus Jakarta Sans';fill:#1A1A1A">What it sees</text><text x="0" y="46" class="ax">days 0–29</text><rect x="${X(0)}" y="14" width="${X(30)-X(0)}" height="30" fill="#1A1A1A"/>`;
  g+=`<text x="0" y="${ph?102:92}" style="font:500 14px 'Plus Jakarta Sans';fill:#1A1A1A">What it must call</text><text x="0" y="${ph?120:110}" class="ax">days 90–179</text><rect x="${X(90)}" y="${ph?88:78}" width="${X(180)-X(90)}" height="30" fill="#ECE7E0" stroke="#1A1A1A" stroke-dasharray="4 3"/><text x="${(X(90)+X(180))/2}" y="${ph?108:98}" text-anchor="middle" style="font:600 13px 'Plus Jakarta Sans';fill:#1A1A1A">still used?</text>`;
  return g+`</svg>`; }

function agBars(rows,fmt,cls=""){ const mx=Math.max(...rows.map(r=>r[1]));
  return `<div class="x-iters ag-bars ${cls}">${rows.map(([t,v,sub])=>`<div class="x-it"><span><b>${t}</b>${sub?`<em>${sub}</em>`:""}</span><i><b style="width:${(v/mx*100).toFixed(1)}%"></b></i><em>${fmt(v)}</em></div>`).join("")}</div>`; }

XVIEWS.agents=function(){
  const M=AG.meta, ch=S.agch||"all", tf=S.agtf||"all", P=AG.payments, X=AG.external, EN=AG.eval_n;
  const succ=AG.successes.filter(s=>tf==="all"||String(s[10])===tf), sN=S.agAll?succ.length:12;
  const stat=(b,t,hl)=>`<div class="${hl?"hl":""}"><b>${b}</b><span>${t}</span></div>`;
  const tog=(key,cur,opts)=>`<span class="h-tog">${opts.map(([v,l])=>`<button class="${v===cur?"on":""}" data-x="agset" data-k="${key}" data-v="${v}" aria-pressed="${v===cur}">${l}</button>`).join("")}</span>`;
  const T=AG.tiers, tierRow=[["0","Dead","no genuine user, endpoint silent"],["1","Alive","answers today, nobody uses it"],["2","Used","1–2 genuine users in days 90–179"],["3","Sustained","3+ users, and not faded"],["4","Breakout","sustained, and 10+ users or $100+ paid"]];
  const flags=Object.entries(AG.flags).sort((a,b)=>b[1]-a[1]).map(([k,v])=>[AG_FLAG[k][0],v,AG_FLAG[k][1]]);
  const best=AG.eval.slice().sort((a,b)=>b[3]-a[3])[0];
  return `<main class="study s-wrap x-page ag-page">
    <span class="s-mono ag-eyebrow">A second study · ERC-8004 AI agents</span>
    <h1 class="s-qtitle">Which AI agents really get <em class="o-word">used</em>?</h1>
    <p class="s-lede">ERC-8004 gives AI agents an on-chain identity on Ethereum and Base. Registering is free, and so is leaving a review. We applied the DApp model's idea of success to the ${comma(M.n_agents)} agents registered by July 2026: after the hype, does anyone still use it?</p>
    <nav class="x-toc" aria-label="On this page">${[["funnel","Registered vs used"],["define","What counts as success"],["fake","Filtering fake use"],["who","Who succeeded"],["traits","What they share"],["predict","Can day 30 tell?"],["watch","Agents to watch"]].map(([a,l],i)=>`<button data-x="xjump" data-v="${a}"><span class="s-mono">${i+1}</span>${l}</button>`).join("")}</nav>
    <div class="x-kpis x-kpis4">${stat(comma(M.n_agents),"agents registered on Base and Ethereum")}${stat(comma(M.n_operators),"operators behind them")}${stat(pct(M.feedback_genuine_share),"of reviews survive the fake-use filters")}${stat(M.n_pos.y_sustained,`agents with sustained real use, of ${comma(M.n_eligible_reps)} old enough to judge`,1)}</div>

    <div class="s-sec" id="x-a-funnel"><h2>1 · Registered is not used</h2>${tog("agch",ch,[["all","Both"],["base","Base"],["eth","Ethereum"]])}</div>
    <figure class="x-fig">${agFunnelFig(ch)}</figure>
    <p class="x-note">Each bar is a step an agent can fail. Most never publish a valid registration file, fewer declare an MCP or A2A service, and about 1% answer when called today. “Operators” merges agents that share an owner or a server. Independent censuses find the same shape: about 0.1% of all registrations are working, distinct agents (<a href="https://lcas.cloud/report" target="_blank" rel="noopener">lcas</a>).</p>

    <div class="s-sec" id="x-a-define"><h2>2 · What counts as success</h2></div>
    <figure class="x-fig">${agTimeFig()}</figure>
    <div class="x-two x-explain2"><div class="x-explain"><p><b>Success</b> is the DApp rule at agent scale. Count an agent's <b>distinct genuine users</b>: reviewers who pass the filters below, plus wallets that paid it through x402. It succeeds when, 90 to 179 days after registering, it has at least 3 of them and has kept at least a quarter of its early rate.</p></div>
      <div class="x-explain"><p>Raw review counts, star averages and registrations are never used: they are the easiest numbers to fake. Copies of the same agent count once. An endpoint that answers today is a tier, not success: it only shows the agent is reachable.</p></div></div>
    <div class="ag-tiers">${tierRow.map(([k,t,l])=>`<div class="${+k>=3?"hl":""}"><b>${comma(T[k]||0)}</b><span><em>${t}</em>${l}</span></div>`).join("")}</div>
    <p class="x-note">${comma(M.n_eligible_reps)} agents registered January–June 2026, old enough for a 180-day outcome. Copies are merged first.</p>

    <div class="s-sec" id="x-a-fake"><h2>3 · Filtering fake use</h2></div>
    <div class="x-two x-split"><div>${agBars(flags,v=>agPct(v))}</div>
      <div class="x-explain"><p>Of ${comma(M.n_feedback)} on-chain reviews, only <b>${pct(M.feedback_genuine_share)}</b> count. A review is dropped if any rule fires, so the shares overlap. A study tracing who funded each reviewer flags 90.6% of Base reviewers as coordinated (<a href="https://arxiv.org/abs/2606.26028" target="_blank" rel="noopener">arXiv 2606.26028</a>).</p>
      ${P?`<p><b>Payments</b> are harder to fake. On Base we read ${comma(P.transfers)} USDC transfers into agent wallets and kept the ${comma(P.x402_transfers)} that are x402 settlements: about $${comma(P.x402_usd)} from ${comma(P.payers)} payers to ${comma(P.wallets_paid)} agent wallets.</p>`:""}</div></div>

    <div class="s-sec" id="x-a-who"><h2>4 · Who succeeded</h2>${tog("agtf",tf,[["all","All "+AG.successes.length],["4","Breakout"],["3","Sustained"]])}</div>
    <p class="x-lead">Almost every success is a paid agent on Base. Paying users, not reviews, are what survive the filters.</p>
    <div class="ag-table" role="table" aria-label="Agents with sustained use"><div class="ag-tr x-th" role="row"><span>Agent</span><span>Registered</span><span>Users, days 0–29</span><span>Users, days 90–179</span><span>Paid, days 90–179</span><span>Tier</span></div>
      ${succ.slice(0,sN).map(s=>`<div class="ag-tr" role="row"><span class="x-nm"><b>${agName(s[2],s[0],s[1])}</b><em>${AG_CHAIN[s[0]]} #${s[1]}${s[9]?" · answers today":""}</em></span><span class="x-mono" data-l="Registered">${monthLabel(s[3])}</span><span class="x-mono" data-l="Users, days 0–29">${comma(s[4])}</span><span class="x-mono" data-l="Users, days 90–179"><b>${comma(s[5])}</b>${s[6]?` <small>${comma(s[6])} paid</small>`:""}</span><span class="x-mono" data-l="Paid, days 90–179">${s[8]?"$"+s[8].toFixed(2):"–"}</span><span><span class="x-band ${AG_TIER[s[10]][1]}">${AG_TIER[s[10]][0]}</span></span></div>`).join("")}</div>
    ${succ.length>12?`<div class="x-more"><button class="x-outline" data-x="agall">${S.agAll?"Show the top 12":"Show all "+succ.length}</button></div>`:""}
    <div class="ag-co"><span class="s-mono">By registration month</span><div class="ag-cot"><div class="ag-cor ag-coh"><span>Month</span><span>Agents</span><span>Declare a service</span><span>Still used</span><span>Sustained</span></div>
      ${AG.cohorts.map(([m,n,d,r,s])=>`<div class="ag-cor"><span>${monthLabel(m)}</span><span class="x-mono">${comma(n)}</span><span class="x-mono">${agPct(d/n)}</span><span class="x-mono">${r} <small>${agPct(r/n)}</small></span><span class="x-mono">${s}</span></div>`).join("")}</div></div>

    <div class="s-sec" id="x-a-traits"><h2>5 · What successful agents have in common</h2></div>
    <div class="x-two x-split"><div>${agBars(AG.drivers.map(d=>[d[0],d[1],`${agPct(d[2])} succeed with it, ${agPct(d[3])} without`]),v=>v.toFixed(1)+"×")}</div>
      <div class="x-explain"><p>How much more often agents with each trait were still used in days 90–179 (success = still used). <b>Early paying users</b> matter most: an agent paid in its first month is ${AG.drivers[0][1].toFixed(0)} times as likely to be in use months later.</p>
      <p>The registration file helps less. Declaring OASF, MCP or A2A, hosting the file on IPFS, and keeping it updated all raise the odds 3–6×. These are signs of a builder who means it, but most agents with them still go unused.</p></div></div>

    <div class="s-sec" id="x-a-predict"><h2>6 · Can day 30 tell?</h2></div>
    <p class="x-lead">The same test as the DApp model: train on earlier registration months, predict a later month it never saw. The target is “still used in days 90–179”: ${EN.pos} of ${comma(EN.n)} agents, ${agPct(EN.base)}.</p>
    <div class="ag-table ag-mt" role="table" aria-label="Model scores on unseen months"><div class="ag-tr x-th" role="row"><span>Model</span><span>ROC-AUC</span><span>PR-AUC</span><span>vs guessing</span><span>Precision in top ${EN.pos}</span></div>
      ${AG.eval.map(e=>`<div class="ag-tr${e[1]===best[1]?" on":""}" role="row"><span><b>${e[0]}</b></span><span class="x-mono" data-l="ROC-AUC">${e[2].toFixed(3)}</span><span class="x-mono" data-l="PR-AUC">${e[3].toFixed(3)}</span><span class="x-mono" data-l="vs guessing">${(e[3]/EN.base).toFixed(1)}×</span><span class="x-mono" data-l="Precision, top ${EN.pos}">${pct(e[4])}</span></div>`).join("")}</div>
    <p class="x-note">The best models rank the real successes about ${(best[3]/EN.base).toFixed(0)} times better than chance. None beats the simple early-users baseline with confidence (operator-level bootstrap; ${best[0].toLowerCase()} gains ${AG.boot.find(b=>b[0]===best[0])?.[1].toFixed(3)??"–"}, interval crossing zero). As with DApps, early use carries most of the signal.</p>
    ${X?`<div class="x-kpis x-kpis4">${stat(X.auc_8004scan_score_for_y_retained.toFixed(2),"8004scan's score as a ranking of our “still used” agents (AUC)")}${stat(X.auc_8004scan_score_for_y_sustained_alive.toFixed(2),"same, for agents still used and answering today")}${stat((X.y_retained_rate_in_8004scan_top_decile/X.y_retained_rate_elsewhere).toFixed(1)+"×","more often still used in 8004scan's top 10%")}${stat(comma(X.n_fetched),"agents checked against 8004scan")}</div>
    <p class="x-note">An outside check: <a href="https://8004scan.io" target="_blank" rel="noopener">8004scan</a> scores every agent on service health, reviews, publisher and metadata. Its score sees today's data, so it is a reference, not a fair contest with our day-30 model.</p>`:""}

    <div class="s-sec" id="x-a-watch"><h2>7 · Agents to watch</h2></div>
    <p class="x-lead">Registered too recently to judge. Ranked by the model's chance that they are still used in days 90–179.</p>
    <div class="ag-table ag-wt" role="table" aria-label="Recent agents scored by the model"><div class="ag-tr x-th" role="row"><span>Agent</span><span>Registered</span><span>Users, days 0–29</span><span>Answers today</span><span>Chance</span></div>
      ${AG.watch.slice(0,S.agwAll?25:10).map(w=>`<div class="ag-tr" role="row"><span class="x-nm"><b>${agName(w[2],w[0],w[1])}</b><em>${AG_CHAIN[w[0]]} #${w[1]}${w[4]?"":" · no service declared"}</em></span><span class="x-mono" data-l="Registered">${monthLabel(w[3])}</span><span class="x-mono" data-l="Users, days 0–29">${comma(w[5])}</span><span data-l="Answers today">${w[6]?"Yes":`<span class="x-na">No</span>`}</span><span class="x-mono" data-l="Chance"><b>${pct(w[7])}</b></span></div>`).join("")}</div>
    <div class="x-more"><button class="x-outline" data-x="agwall">${S.agwAll?"Show the top 10":"Show all 25"}</button></div>
    <p class="x-note">Scores come from boosted trees trained on every judged month. Early users weigh heaviest, so a high chance mostly means real use has already started.</p>

    <div class="s-sec"><h2>Sources and limits</h2></div>
    <div class="x-two"><div class="x-explain"><p>Everything is read from the chain: the three ERC-8004 registries on Base and Ethereum, the registration files they point to, today's MCP and A2A endpoints, and USDC settlements into agent wallets. Code and full method: <span class="s-mono">erc8004_success/</span>.</p>
      <p>Research behind the definition: <a href="https://lcas.cloud/report" target="_blank" rel="noopener">lcas census</a>, <a href="https://arxiv.org/abs/2606.26028" target="_blank" rel="noopener">Can Trustless Agents Be Trusted?</a>, <a href="https://onchainagentintel.io/blog/paid-means-three-different-things" target="_blank" rel="noopener">Onchain Agent Intel</a>, <a href="https://github.com/erc-8004/erc-8004-contracts/blob/master/ERC8004SPEC.md" target="_blank" rel="noopener">the ERC-8004 spec</a>.</p></div>
      <div class="x-explain"><p><b>Limits.</b> Reviewers are not yet grouped by who funded them, the strongest fake-use signal in the research. HTTPS registration files show today's version. Endpoints were checked once. Payments are read on Base only. Data up to ${M.data_end}.</p></div></div>
  </main>`; };
XACT.agset=t=>{ S[t.dataset.k]=t.dataset.v; if(t.dataset.k==="agtf") S.agAll=false; xRe(); };
XACT.agall=()=>{ S.agAll=!S.agAll; xRe(); };
XACT.agwall=()=>{ S.agwAll=!S.agwAll; xRe(); };
