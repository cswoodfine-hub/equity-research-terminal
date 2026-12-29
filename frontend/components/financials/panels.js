// The Financials tab's panels, each as HTML. main.js puts them on the page and fits them.
import {MINUS, DASH, SIGN, MON, esc, has, fix, pct, scale, cash, day, dm, my, mys, daysOf, near, tone, ord, change, pick, over, yoy, periodOf, bridge} from "./core.js";

export const productsOf=(d,basis)=>d.prod[basis]||d.prod[basis==='Q'?'A':'Q'];
const COST=[['cogs','Cost of sales','var(--blue)',1],['rd','R&D','var(--pipe)',1],['sga','SG&A','var(--teal)',1],['opex_other','Other operating','var(--blue)',.45],['pretax_other','Other costs','var(--blue)',.45],['other','Tax and other','var(--teal)',.45]];
const USE=[['capex','Capex','var(--blue)',1],['acquisitions','Acquisitions','var(--pipe)',1],['buybacks','Buybacks','var(--teal)',1],['dividends','Dividends','var(--teal)',.45]];
/* Where each panel's figures come from, said on its heading. */
const FROM={
  biz:'The statements as filed: 10-Q, 10-K and 20-F as tagged for the SEC, or the company\u2019s own workbook for Roche and Bayer. Figures in italics are worked out, not filed. A period\u2019s name opens its filing.',
  sold:'Results releases and annual reports, a product at a time. Point at a row for its source.',
  profit:'The change in net income on a year, split along the income statement as filed. The bars add to the last row.',
  outs:'Dated readouts from the terminal\u2019s own calendar that fall before the cash runs out at the last twelve months\u2019 burn.',
  land:'Nasdaq for EPS and the analysts\u2019 figure, daily closes for the shares, the results release for guidance.',
  year:'Revenue for the year to date as filed, and guidance as read from each release.',
  reach:'Cash and investments at the latest balance sheet and anything raised since, run down at the last twelve months\u2019 burn.',
  cash:'Balance sheets as filed. Cash takes in the investments the company can sell.',
  group:'Each company\u2019s last full year as filed, highest first. A rank says where a figure stands, not whether it is good.'};
export const head=(t,sub='',right='',from='')=>`<div class="h"><h2${from?` data-tip="${FROM[from]}"`:''}>${t}</h2>${sub?`<span class="s m el">${sub}</span>`:''}${right?`<div class="r">${right}</div>`:''}</div>`;
const sw=(name,opts,on)=>`<div class="sw" role="group">${opts.map(([v,l,off])=>`<button data-set="${name}" data-v="${v}" aria-pressed="${v===on}"${off?' disabled':''}>${l}</button>`).join('')}</div>`;
function spark(v,color='#7f949b'){
  const r=v.filter(has);if(r.length<3)return '';
  const lo=Math.min(...r),hi=Math.max(...r),k=hi-lo||1,n=v.length;
  const xy=v.map((x,i)=>has(x)?[4+i/(n-1)*92,30-(x-lo)/k*24]:null).filter(Boolean),pts=xy.map(p=>p.map(z=>z.toFixed(1)).join(','));
  const e=xy[xy.length-1];
  return `<svg viewBox="0 0 100 36" preserveAspectRatio="none" aria-hidden="true"><polygon points="${pts[0].split(',')[0]},36 ${pts.join(' ')} ${e[0]},36" fill="${color}" opacity=".13"/><polyline points="${pts.join(' ')}" fill="none" stroke="${color}" stroke-width="1.5" vector-effect="non-scaling-stroke"/></svg>`;
}
const run=v=>{const r=v.filter(has);if(r.length<2)return '<span></span>';const hi=Math.max(...r),n=v.length;if(!(hi>0))return '<span></span>';
  return `<svg viewBox="0 0 50 16" style="height:1.05rem;width:100%" aria-hidden="true">${v.map((x,i)=>has(x)?`<rect x="${i*50/n+.8}" y="${16-Math.max(1,x/hi*15)}" width="${50/n-1.6}" height="${Math.max(1,x/hi*15)}" rx="1" fill="${i===n-1?'#62B08F':'#48616a'}"/>`:'').join('')}</svg>`};

/* ---- the report, and eight figures ---- */
function tilesOf(d,ax){
  const c=d.ccy,L=ax.last,rev=pick(ax,'revenue'),shares=ax.get('income','WeightedAverageDilutedShares'),eps=ax.get('income','EarningsPerShareDiluted');
  const money=(k,name,v,line,better=1,sub)=>{const ch=change(v[L],yoy(ax,v),better);const [a,u]=scale(v[L]);return {k,name,v:a,u,run:v,line,d:ch?`<b class="${ch.c}">${ch.t}</b>`:'',sub}};
  const share=(k,name,v,line,better)=>{const w=yoy(ax,v),x=has(v[L])&&has(w)?(v[L]-w)*100:null;return {k,name,v:has(v[L])?fix(v[L]*100,1):DASH,u:has(v[L])?'%':'',run:v,line,d:has(x)?`<b class="${better?tone(x):''}">${x>0?'+':''}${fix(x,1)} pts</b>`:''}};
  const fcf=ax.s.map(r=>has(r.cfo)&&has(r.capex)?r.cfo-r.capex:null),net=pick(ax,'net');
  const E=has(eps[L])?{k:'eps',name:'EPS, diluted',v:fix(eps[L],2),u:'',run:eps,line:'income:EarningsPerShareDiluted',d:(x=>x?`<b class="${x.c}">${x.t}</b>`:'')(change(eps[L],yoy(ax,eps)))}:{k:'eps',name:'EPS, diluted',v:DASH,u:'',run:eps,d:'<span class="m">not on file</span>'};
  if(d.clin){
    const r=d.run,bal=ax.liquid;
    const [ca,cu]=scale(r.available),[ba,bu]=scale(has(r.burn_annual)&&r.burn_annual<0?-r.burn_annual:null);
    const w=yoy(ax,shares),dil=has(shares[L])&&has(w)&&w>0?shares[L]/w-1:null;
    return [
      {k:'cash',name:r.includes_investments?'Cash, investments':'Cash',v:ca,u:cu,run:bal,line:'balance:CashAndEquivalents',d:`<span class="m">${r.raised_since?'incl. '+cash(r.raised_since,c)+' raised since '+mys(r.cash_as_of):r.cash_as_of?my(r.cash_as_of):''}</span>`},
      {k:'burn',name:'Burn, a year',v:ba,u:bu,run:ax.s.map(x=>has(x.cfo)?-x.cfo:null),line:'cashflow:CashFlowOperating',d:`<span class="m">${bu?'last twelve months':'no burn: operations bring cash in'}</span>`},
      {k:'run',name:'Runway',v:has(r.runway_months)?fix(r.runway_months,0):DASH,u:has(r.runway_months)?' months':'',run:[],d:`<span class="m">${r.cash_out?'to '+my(r.cash_out)+' at this burn':'not worked out'}</span>`},
      money('net',net[L]<0?'Net loss':'Net income',net,'income:NetIncomeLoss'),
      money('rd','R&D',pick(ax,'rd'),'income:ResearchAndDevelopmentExpense',0),
      money('sga','SG&A',pick(ax,'sga'),'income:SellingGeneralAndAdministrative',0),
      E,
      {k:'sh',name:'Diluted shares',v:has(shares[L])?fix(shares[L]/1e6,1):DASH,u:has(shares[L])?'mm':'',run:shares,line:'income:WeightedAverageDilutedShares',d:has(dil)?`<b class="${dil>.02?'flag':''}">${pct(dil,1,true)} on a year</b>`:''}];
  }
  const I=d.cash,when=(I.inputs||{}).balance_sheet_as_of,now=has(I.net_debt)?I.net_debt:ax.nd[L],w=when&&near(when,ax.ends[L])?yoy(ax,ax.nd):null;
  return [
    money('revenue','Revenue',rev,'income:Revenues'),
    share('gm','Gross margin',over(pick(ax,'gross'),rev),'income:GrossProfit',true),
    share('rd','R&D / sales',over(pick(ax,'rd'),rev),'income:ResearchAndDevelopmentExpense'),
    share('sga','SG&A / sales',over(pick(ax,'sga'),rev),'income:SellingGeneralAndAdministrative'),
    money('net',net[L]<0?'Net loss':'Net income',net,'income:NetIncomeLoss'),
    E,
    money('fcf','Free cash flow',fcf,'cashflow:FreeCashFlow'),
    {...(([a,u])=>({v:a,u}))(scale(has(now)?Math.abs(now):null)),k:'nd',name:(now<0?'Net cash':'Net debt')+(when?', '+mys(when):''),run:ax.nd.map(v=>has(v)?(now<0?-v:v):null),line:'balance:NetDebt',d:has(now)&&has(w)?`<span class="m">${now<0===w<0?`${cash(Math.abs(w),c)} a year before`:`from net ${w<0?'cash':'debt'} of ${cash(Math.abs(w),c)}`}</span>`:''}];
}
export function lead(d,ax,S){
  const R=d.rep,rp=R.report,v=R.verdict,L=ax?ax.last:0;
  const file=rp&&rp.filing;
  const when=rp?`${rp.quarter_end?my(rp.quarter_end+'-01')+' quarter, reported ':'Reported '}${day(rp.reported_on)}${file&&file.url?`, <a class="lk" href="${esc(file.url)}" target="_blank" rel="noopener">${esc(file.form_type||'filing')}</a>`:''}`:'';
  const cls=v?(v.tone==='flag'?'mixed':v.tone):'';
  const t=ax?tilesOf(d,ax):[];
  return `<section class="p lead"><div class="h">${v?`<span class="chip ${cls}">${v.tone==='up'?'\u25b2 ':v.tone==='down'?'\u25bc ':''}${esc(v.word)}</span>`:''}<span class="say el">${d.failed.length?`<b class="flag">Did not load: ${esc(d.failed.join(', '))}. Reload the page to try again.</b> `:''}${d.failed.includes('the results report')?'':esc((R.sentence||[]).join(' ').replace(/the street/g,'analysts').replace(/The shares (rose|fell) 0\.0% on the day/,'The shares were flat on the day'))||`<span class="m">No results report is on file for ${esc(d.n)}, so there is no verdict to show.</span>`}</span>
  <div class="r"><span class="s m n">${when}</span><span ${d.Q&&d.A?'':`data-tip="${esc(d.n)} has no ${d.Q?'full years':'single quarters'} of its statements on file, so the page shows ${d.Q?'quarters':'years'}."`}>${sw('basis',[['Q','Quarters',!d.Q],['A','Years',!d.A]],S.basis)}</span></div></div>
  <div class="tiles">${t.map(x=>`<button class="tile" ${x.line?`data-line="${x.line}" aria-pressed="${S.view===x.line}"`:''}>${spark(x.run,x.k==='net'&&x.v[0]!==MINUS||x.k==='revenue'||x.k==='fcf'?'#62B08F':'#7f949b')}<span class="k">${x.name}${x.k==='revenue'&&ax?', '+ax.labels[L]:''}</span><span class="v">${x.v}<small>${x.u}</small></span><span class="d">${x.d||'&nbsp;'}</span></button>`).join('')}</div></section>`;
}

/* ---- the business, over its statements ---- */
const RATIO={income:(ax)=>{const r=pick(ax,'revenue'),pt=ax.get('income','IncomeBeforeTax'),tx=ax.get('income','IncomeTaxExpense');return [['Gross margin',over(pick(ax,'gross'),r)],['R&D / sales',over(pick(ax,'rd'),r)],['SG&A / sales',over(pick(ax,'sga'),r)],['Net margin',over(pick(ax,'net'),r)],['Tax rate',over(tx,pt)]]},
  balance:ax=>{const a=ax.get('balance','TotalCurrentAssets'),l=ax.get('balance','TotalCurrentLiabilities');return [['Current ratio',over(a,l),'x']]},
  cashflow:ax=>{const f=ax.lines.cashflow.find(l=>l.k==='FreeCashFlow'),o=ax.lines.cashflow.find(l=>l.k==='CashFlowOperating');return [['Free cash flow / sales',f?over(f.v,ax.base.cashflow):[]]]}};
const unitOf=u=>u==='shares'?[1e6,1,', mm']:u&&u.includes('/')?[1,2,'']:null;
/* A ratio past ten times its base reads as a multiple. */
const rate=v=>Math.abs(v)>=9.995?fix(v,0)+'\u00d7':fix(v*100,Math.abs(v)>=1?0:1)+'%',per=v=>Math.abs(v)>=9.995?fix(v,0)+'\u00d7':fix(v*100,Math.abs(v)>=1?0:1);
function tableRows(ax,S,d){
  const st=S.stmt,ls=ax.lines[st],big=Math.max(...ls.filter(l=>!unitOf(l.u)).flatMap(l=>l.v.filter(has).map(Math.abs)),0)>=1e9;
  const M=big?1e9:1e6,rows=[];
  for(const l of ls){
    const u=unitOf(l.u);let v=l.v,f=x=>fix(x,u?(Math.abs(x)>=1e3?0:u[1]):big?2:1),name=esc(l.n);
    if(S.lens==='abs')v=v.map(x=>has(x)?x/(u?u[0]:M):null),name+=u?u[2]:'';
    else if(S.lens==='share'){if(u)continue;v=over(v,ax.base[st]);f=per}
    else{v=v.map((x,i)=>{const w=ax.ago[i]>=0?l.v[ax.ago[i]]:null;return has(x)&&has(w)&&w!==0&&(x>0)===(w>0)?x/w-1:null});f=per}
    rows.push({cls:l.role+(S.view===st+':'+l.k?' on':''),name,note:l.note,line:st+':'+l.k,cells:v.map((x,i)=>({t:has(x)?f(x):DASH,neg:x<0,gap:!has(x),der:l.d[i]===1&&S.lens==='abs'}))});
  }
  if(S.lens==='abs')for(const [n,v,k] of RATIO[st](ax)){if(!v.some(has))continue;rows.push({cls:'ratio',name:n,note:'Worked out here from the lines above',cells:ax.ends.map((_,i)=>({t:has(v[i])?(k==='x'?fix(v[i],2)+'\u00d7':rate(v[i])):DASH,neg:v[i]<0,gap:!has(v[i])}))})}
  // A short income statement leaves room, so the cash it runs on goes under it.
  if(st==='income'&&S.lens==='abs'&&rows.length<=11&&ax.n>1){
    const put=(n,v,line,note)=>{if(v.some(x=>has(x)&&x!==0))rows.push({cls:'ratio'+(S.view===line?' on':''),name:n,line,note,cells:v.map(x=>({t:has(x)?fix(x/M,big?2:1):DASH,neg:x<0,gap:!has(x)}))})};
    put('Cash from operations',pick(ax,'cfo'),'cashflow:CashFlowOperating',S.basis==='Q'?'Each quarter alone, worked out from the year to date as filed':'');
    put('Cash',ax.get('balance','CashAndEquivalents'),'balance:CashAndEquivalents','From the balance sheet');put('Short-term investments',ax.get('balance','ShortTermInvestments'),'balance:ShortTermInvestments','From the balance sheet');put('Long-term investments',ax.get('balance','LongTermInvestments'),'balance:LongTermInvestments','From the balance sheet');put('Total debt',ax.get('balance','TotalDebt'),'balance:TotalDebt','From the balance sheet');put('Equity',(ax.lines.balance.find(l=>/equity/i.test(l.n)&&!/liab/i.test(l.n))||{v:[]}).v,'balance:'+(ax.lines.balance.find(l=>/equity/i.test(l.n)&&!/liab/i.test(l.n))||{}).k,'From the balance sheet')}
  return {rows,unit:S.lens==='abs'?`${d.ccy} ${big?'bn':'mm'}`:S.lens==='share'?(st==='balance'?'% of total assets':'% of sales'):'% on a year before'};
}
export function biz(d,ax,S){
  if(!ax)return `<section class="p biz">${head('The business, period by period','','','biz')}<p class="note" style="padding:0 .9rem">No statements are on file for ${esc(d.n)}.</p></section>`;
  const {rows,unit}=tableRows(ax,S,d),line=S.view.includes(':');
  const l=line&&ax.lines[S.view.split(':')[0]].find(x=>x.k===S.view.split(':')[1]);
  const hasCash=ax.s.some(r=>has(r.cfo)&&(r.cfo>0||r.capex>0));
  const views=[['income',d.clin?'What it spends':'Revenue to profit'],['rates','Growth and margin',!ax.s.some(r=>r.revenue>0&&has(r.growth))],['cash','Where the cash went',!hasCash]];
  if(l)views.push([S.view,esc(l.n)]);
  return `<section class="p biz">${head('The business, period by period','',sw('view',views,S.view),'biz')}
  <div class="ax" id="ax" style="--np:${ax.n}"><div class="draw" id="draw"></div>
  <div class="ctl">${sw('stmt',[['income','Income'],['balance','Balance sheet'],['cashflow','Cash flow']].filter(([k])=>ax.lines[k].length),S.stmt)}${sw('lens',[['abs','Figures'],['share',S.stmt==='balance'?'% of assets':'% of sales',S.stmt!=='balance'&&!ax.base[S.stmt].some(v=>v>0)],['growth','Growth']],S.lens)}<span class="s m el">${S.stmt==='cashflow'&&S.basis==='Q'?'as filed, from the start of the year':'a row is drawn above when pressed'}</span></div>
  <div class="per"><span>${unit}</span>${ax.labels.map((x,i)=>{const n=S.stmt==='income'?x:(ax.names[S.stmt][i]||x);const f=ax.file[i];return f?`<a href="${esc(f[2])}" target="_blank" rel="noopener" data-tip="${esc(n)}: from the ${f[0]} filed ${day(f[1])}. Press to open it.">${esc(n)}</a>`:`<span>${esc(n)}</span>`}).join('')}</div>
  <div class="st" id="st" data-rows="${rows.length}">${rows.map(r=>`<div class="sr ${r.cls}" ${r.line?`data-line="${r.line}" tabindex="0" role="button"`:'style="cursor:default"'}><span data-tip="${r.name}${r.note?'\n'+esc(r.note):''}">${r.name}</span>${r.cells.map(c=>`<span class="${c.neg?'neg ':''}${c.gap?'g ':''}${c.der?'der':''}">${c.t}</span>`).join('')}</div>`).join('')}</div>
  <div class="band" id="band" hidden></div></div></section>`;
}
/* the drawing above the table: one view of the chain, or one line of a statement */
export function draw(d,ax,S,box,hot){
  if(!box.clientWidth||box.clientHeight<40)return;
  const W=box.clientWidth,H=box.clientHeight,lw=parseFloat(getComputedStyle(box.parentElement.querySelector('.per>:first-child')).width),slot=(W-lw)/ax.n,x=i=>lw+slot*(i+.5),bw=Math.min(slot*.66,46);
  const top=19,base=H-7,at=hot??ax.last,row=ax.s[at]||{},out=[];
  const sum=v=>v.reduce((a,b)=>a+b,0),stackTop=(r,K)=>sum(K.map(([k])=>r[k]>0?r[k]:0));
  let key=[],unit,big;
  const bandChart=(K,came,kept,names)=>{
    const hi=Math.max(...ax.s.map(r=>Math.max(r[came]||0,stackTop(r,K)+Math.max(kept(r)||0,0))),1);big=hi>=1e9;const M=big?1e9:1e6,y=v=>base-v/hi*(base-top);
    unit=(SIGN[d.ccy]||d.ccy+' ').trim()+(big?'bn':'mm');
    ax.s.forEach((r,i)=>{let acc=0;const dim=hot!=null&&i!==at?.55:1,g=[];
      for(const [k,,c,o] of K){const v=r[k];if(!(v>0))continue;g.push(`<rect x="${x(i)-bw/2}" y="${y(acc+v)}" width="${bw}" height="${Math.max(y(acc)-y(acc+v)-.8,.6)}" fill="${c}" opacity="${o}" rx="1.5"/>`);acc+=v}
      const kp=kept(r);
      if(kp>0)g.push(`<rect x="${x(i)-bw/2}" y="${y(acc+kp)}" width="${bw}" height="${Math.max(y(acc)-y(acc+kp)-.8,.6)}" fill="url(#gr)" rx="1.5"/>`);
      else if(has(kp)&&kp<0&&acc>(r[came]||0))g.push(`<rect x="${x(i)+bw/2+1.5}" y="${y(acc)}" width="2.5" height="${y(Math.max(r[came]||0,0))-y(acc)}" fill="var(--down)"/>`);
      const topv=Math.max(acc+Math.max(kp||0,0),r[came]||0);
      const say=d.clin&&came==='revenue'&&has(kp)&&kp<0?kp:r[came];
      if(topv>0&&has(say))g.push(`<text x="${x(i)}" y="${y(came==='cfo'&&r[came]>0?r[came]:topv)-5}" text-anchor="middle" ${i===at||came==='cfo'?'class="hi"':''} ${came==='cfo'?'paint-order="stroke" stroke="#111B1F" stroke-width="3"':''} ${say<0?'style="fill:var(--downt)"':''}>${fix(say/M,big?1:Math.abs(say/M)<10?1:0)}</text>`);
      out.push(`<g opacity="${dim}">${g.join('')}</g>`)});
    let p='';ax.s.forEach((r,i)=>{if(!has(r[came])||r[came]<=0){p+=' ';return}const yy=y(r[came]);p+=(i&&has(ax.s[i-1][came])&&ax.s[i-1][came]>0?'L':'M')+(x(i)-bw/2-3)+' '+yy+'L'+(x(i)+bw/2+3)+' '+yy});
    if(p.trim())out.push(`<path d="${p}" fill="none" stroke="#E8EDEA" stroke-width="1.5" stroke-linejoin="round" style="filter:drop-shadow(0 0 4px #e8edea66)"/>`);
    const f=v=>fix(v/M,big?2:1);
    if(has(row[came]))key.push(['ln','#E8EDEA',1,names[0],f(row[came]),1]);
    const kp=kept(row);if(has(kp))key.push(['',kp<0?'var(--down)':'#4C9A7A',1,kp<0?names[2]:names[1],f(names[3]&&kp<0?-kp:kp),1]);
    [...K].reverse().forEach(([k,n,c,o])=>{if(has(row[k])&&row[k]!==0)key.push(['',c,o,row[k]<0?(k==='other'?'Tax, other':'Other')+' gain':n,f(row[k])])});
  };
  if(S.view==='income')bandChart(COST,'revenue',r=>r.net,['Revenue','Net income','Net loss']);
  else if(S.view==='cash')bandChart(USE,'cfo',r=>has(r.cfo)?r.cfo-stackTop(r,USE):null,['Operating cash','Cash kept','From reserves',1]);
  else if(S.view==='rates'){
    const rev=pick(ax,'revenue'),L=[['Growth','#E8EDEA',pick(ax,'growth')],['Gross margin','var(--teal)',over(pick(ax,'gross'),rev)],['Net margin','var(--upt)',over(pick(ax,'net'),rev)],['R&D / sales','var(--pipet)',over(pick(ax,'rd'),rev)]].filter(l=>l[2].some(has));
    const all=L.flatMap(l=>l[2].filter(has)).sort((a,b)=>a-b);const hi=Math.min(all[all.length-1],1.2),lo=Math.max(Math.min(all[0],0),-.6),y=v=>base-3-(Math.max(lo,Math.min(hi,v))-lo)/(hi-lo||1)*(base-top-3);
    for(let g=Math.ceil(lo/.25)*.25;g<=hi+1e-9;g+=.25)out.push(`<line x1="${lw}" x2="${W}" y1="${y(g)}" y2="${y(g)}" stroke="${Math.abs(g)<1e-9?'#3a5059':'#1c2b30'}"/><text x="${W-2}" y="${y(g)-3}" text-anchor="end" opacity=".75">${fix(g*100,0)}%</text>`);
    for(const [n,c,v] of L){let p='',pen=false;v.forEach((q,i)=>{if(!has(q)){pen=false;return}p+=(pen?'L':'M')+x(i)+' '+y(q);pen=true});out.push(`<path d="${p}" fill="none" stroke="${c}" stroke-width="2" stroke-linejoin="round"/>`);v.forEach((q,i)=>{if(has(q))out.push(`<circle cx="${x(i)}" cy="${y(q)}" r="${i===at?4:2.4}" fill="${q>hi||q<lo?'#111B1F':c}" stroke="${q>hi||q<lo?c:'#111B1F'}" stroke-width="1.5"/>`)});
      if(has(v[at]))key.push(['ln',c,1,n,pct(v[at],1,n==='Growth')])}
    unit='%';
  }else{
    const [st,k]=S.view.split(':'),l=ax.lines[st].find(z=>z.k===k);if(!l)return;let v=l.v;
    // a quarter's own cash: the series behind the chart, never the year-to-date the grid prints
    const own={CashFlowOperating:'cfo',CapitalExpenditure:'capex',DividendsPaid:'dividends',ShareRepurchases:'buybacks'};let worked='';
    if(st==='cashflow'&&S.basis==='Q'){v=own[k]?pick(ax,own[k]):k==='FreeCashFlow'?ax.s.map(r=>has(r.cfo)&&has(r.capex)?r.cfo-r.capex:null):l.v;worked=own[k]||k==='FreeCashFlow'?'each quarter alone':'from the start of the year'}
    const r=v.filter(has),u=unitOf(l.u);if(!r.length)return;big=Math.max(...r.map(Math.abs))>=1e9;const M=u?u[0]:big?1e9:1e6,P=u?u[1]:big?1:1;
    const hi=Math.max(0,...r),lo=Math.min(0,...r),t2=lo<0&&hi===0?6:top,b2=lo<0?base-12:base,y=q=>b2-(q-lo)/(hi-lo||1)*(b2-t2);
    out.push(`<line x1="${lw}" x2="${W}" y1="${y(0)}" y2="${y(0)}" stroke="#2E4249"/>`);
    v.forEach((q,i)=>{if(!has(q))return;const a=y(q),z=y(0);out.push(`<rect x="${x(i)-bw/2}" y="${Math.min(a,z)}" width="${bw}" height="${Math.max(1,Math.abs(a-z))}" rx="2" fill="${q<0?'var(--down)':i===at?'url(#gr)':'#41606a'}" opacity="${q<0&&i!==at?.6:1}"/><text x="${x(i)}" y="${q>=0?a-5:a+12}" text-anchor="middle" ${i===at?'class="hi"':''}>${fix(q/M,u?P:Math.abs(q/M)<10?Math.max(P,1):P)}</text>`)});
    unit=u?(l.u==='shares'?'mm':d.ccy+' a share'):(SIGN[d.ccy]||'').trim()+(big?'bn':'mm');
    key.push(['',v[at]<0?'var(--down)':'#4C9A7A',1,esc(l.n),has(v[at])?fix(v[at]/M,u?P:2):DASH,1]);
    const w=ax.ago[at]>=0?v[ax.ago[at]]:null,ch=change(v[at],w,0);
    if(has(w))key.push(['','transparent',1,'a year before',fix(w/M,u?P:2)]);if(ch)key.push(['','transparent',1,'change',ch.t]);
    if(worked)key.push(['','transparent',1,`<span class="m">${worked}</span>`,'']);
  }
  box.innerHTML=`<svg aria-label="Chart, ${ax.labels[0]} to ${ax.labels[ax.last]}" role="img"><defs><linearGradient id="gr" x1="0" x2="0" y1="0" y2="1"><stop offset="0" stop-color="#69BB98"/><stop offset="1" stop-color="#43876c"/></linearGradient></defs>${out.join('')}</svg>
  <div class="key"><div class="w">${esc(ax.labels[at])}<span class="m s">${unit||''}</span></div>${key.map(([c,f,o,n,v,t])=>`<div class="${t?'t':''}"><i class="${c}" style="background:${f};opacity:${o}"></i><span class="el">${n}</span><b>${v}</b></div>`).join('')}</div>`;
}

/* ---- what drove it ---- */
function bars(rows,max){return rows.map(r=>{if(!has(r.add))return r;r.bar=`<div class="bar"><i style="${r.add>=0?`left:${r.mid}%`:`right:${100-r.mid}%`};width:${Math.abs(r.add)/max*r.sp}%;background:${r.add>=0?'var(--up)':'var(--down)'}"></i><u style="left:${r.mid}%"></u></div>`;return r})}
const row=r=>`<div class="rw dr ${r.cls||''}" ${r.tip?`data-tip="${esc(r.tip)}"`:''}><span class="el ${r.dim?'m':''}">${esc(r.n)}</span>${r.run||'<span></span>'}<span class="f">${r.now}</span><span class="f ${r.c||''}">${r.ch}</span>${r.bar||`<span class="s m">${r.add2||''}</span>`}</div>`;
const srcOf=r=>r.src==='earnings_exhibit'?"the company's results release":r.src==='sec_fsds'?'the annual report, as tagged for the SEC':r.src.replace(/_/g,' ');
export function products(d,ax,S,cap){
  const P=productsOf(d,S.basis),c=d.ccy;if(!P||!P.rows.length)return null;
  const same=P.rows.filter(r=>r.u===c).sort((a,b)=>b.v-a.v);if(!same.length)return null;
  const own=!!d.prod[S.basis],i=own?periodOf(P,ax):-1;
  const rev=i>=0?ax.s[i].revenue:null,revW=i>=0&&ax.ago[i]>=0?ax.s[ax.ago[i]].revenue:null;
  const any=same.some(r=>has(r.was)),tot=same.reduce((a,r)=>a+r.v,0),ties=has(rev)&&has(revW)&&any&&tot<=rev*1.001;
  const pre=same.slice(0,cap),dl=r=>has(r.was)?r.v-r.was:null,rest=ties?(rev-revW)-pre.reduce((a,r)=>a+(dl(r)||0),0):null;
  const adds=[...same.map(dl),rest,ties?rev-revW:null].filter(has),mx=Math.max(...adds,0),mn=Math.min(...adds,0),span=mx-mn||1,mid=-mn/span*100;
  const f=v=>fix(v/1e6,tot<1e9?1:0),tip=r=>`${r.n}: ${cash(r.v,c)} in ${P.label}${has(r.was)?`, ${cash(r.was,c)} in ${P.prev}, ${cash(r.v-r.was,c,true)}`:`. No ${P.prev} figure is on file`}\nSource: ${srcOf(r)}${r.note?'\n'+r.note:''}`;
  const mk=r=>({n:r.n,run:run(r.run),now:f(r.v),ch:has(r.was)?(r.was>0?(r.v/r.was>=9.995?fix(r.v/r.was,0)+'\u00d7':pct(r.v/r.was-1,0,true)):''):'',c:has(r.was)?tone(r.v-r.was):'',add:any?dl(r):null,mid,sp:100,add2:any?'no '+P.prev:'',tip:tip(r)});
  const top=same[0].v,share=r=>`<div class="rw dr" data-tip="${esc(tip(r))}"><span class="el">${esc(r.n)}</span>${run(r.run)}<span class="f">${f(r.v)}</span><span class="f m">${rev&&tot<=rev*1.001?pct(r.v/rev,0):''}</span><div class="bar"><i style="left:0;width:${r.v/top*100}%;background:var(--up)"></i></div></div>`;
  const B=rs=>any?bars(rs.map(mk),span).map(row).join(''):rs.map(share).join('');
  const tail=ties?bars([{n:'Everything else',tip:`Reported revenue less the products above: ${cash(rev-pre.reduce((a,r)=>a+r.v,0),c)} in ${P.label}. A product with no ${P.prev} figure on file has its growth in here.`,now:f(rev-pre.reduce((a,r)=>a+r.v,0)),ch:'',add:rest,mid,sp:100,dim:1},{n:'Revenue',cls:'tt',now:f(rev),ch:pct(rev/revW-1,1,true),c:tone(rev-revW),add:rev-revW,mid,sp:100}],span).map(row).join(''):!any&&rev&&tot<=rev*1.001?`<div class="rw dr" data-tip="Reported revenue less the products above. What is in it is not on file product by product for ${P.label}."><span class="m el">Everything else</span><span></span><span class="f">${f(rev-pre.reduce((a,r)=>a+r.v,0))}</span><span class="f m">${pct(1-pre.reduce((a,r)=>a+r.v,0)/rev,0)}</span><span class="s m">not split</span></div>`:'';
  return {n:same.length,shown:pre.length,html:`${head(any?'What drove sales':'What sold',any?`${P.label} on ${P.prev}`:`${P.label}, no ${P.prev} on file`,same.length>pre.length?`<button class="all" data-drop="prod">All ${same.length}</button>`:'','sold')}<div class="fill"><div class="rw hd dr"><span>${c} mm</span><span class="n">${P.cols.length>1?P.cols.length+(P.end?' qtrs':' yrs'):''}</span><span class="f">${P.label}</span><span class="f">${any?'change':rev&&tot<=rev*1.001?'of sales':''}</span><span class="n">${any?'added':''}</span></div>${B(pre)}${tail}</div>`,drop:()=>B(same)};
}
/* The change in profit, a line at a time. It is arithmetic: the lines add to the last row. */
export function profit(d,ax,S){
  const c=d.ccy,B=bridge(ax);if(!B)return null;
  const a=B.now,b=B.was,its=B.parts,big=Math.max(Math.abs(a.revenue||0),Math.abs(a.net))>=1e9,f=v=>big?fix(v/1e6,0):fix(v/1e6,1);
  const adds=[...its.map(r=>r.add),a.net-b.net],mx=Math.max(...adds,0),mn=Math.min(...adds,0),span=mx-mn||1,mid=-mn/span*100;
  const mk=r=>({n:r.n,run:r.k&&r.k!=='other'?run(pick(ax,r.k).slice(-5)):'',now:has(r.x)?f(r.x):'',ch:has(r.x)&&r.y>0&&r.x>=0?(r.x/r.y>10?fix(r.x/r.y,0)+'\u00d7':pct(r.x/r.y-1,0,true)):'',add:r.add,mid,sp:100,tip:`${r.t?r.t+'\n':''}${has(r.x)?`${cash(r.x,c)} against ${cash(r.y,c)} in ${B.before}. `:''}${r.add>=0?'Added':'Took'} ${cash(Math.abs(r.add),c)} ${r.add>=0?'to':'from'} the result.`});
  const ch=change(a.net,b.net);
  return {html:`${head(d.clin?'What drove the result':'What drove profit',`${B.label} on ${B.before}`,'','profit')}<div class="fill"><div class="rw hd dr"><span>${c} mm</span><span class="n">${Math.min(5,ax.n)} ${S.basis==='Q'?'qtrs':'yrs'}</span><span class="f">${B.label}</span><span class="f">change</span><span class="n"><span class="down">cost</span> / <span class="up">helped</span></span></div>${bars([...its.map(mk),{n:a.net<0?'Net loss':'Net income',cls:'tt',now:f(a.net),ch:a.net>0&&b.net>0?(a.net/b.net>=9.995?fix(a.net/b.net,0)+'\u00d7':pct(a.net/b.net-1,0,true)):'',c:tone(a.net-b.net),add:a.net-b.net,mid,sp:100,tip:`${cash(a.net,c)} against ${cash(b.net,c)}. The bars above add to this change of ${cash(a.net-b.net,c,true)}.`}],span).map(row).join('')}</div>`};
}
/* the dated readouts the cash pays for */
export function readouts(d){
  const k=(d.run.catalysts_in_runway||[]);if(!d.clin||!k.length)return null;
  return {html:`${head('Readouts the cash pays for',k.length>6?`the first 6 of ${k.length}`:'','','outs')}<div class="fill">${k.slice(0,6).map(c=>`<div class="rw ro" data-tip="${esc(c.title+'\n'+(c.date_confidence==='estimated'?'Estimated date':'Dated')+': '+c.expected_date)}"><span class="mo" style="color:var(--pipet)">${my(c.expected_date)}</span><span>${esc(c.title)}</span></div>`).join('')}</div>`};
}

/* ---- how it landed ---- */
export function landed(d,cap){
  const H=d.rep.history||[],D=d.rep.day,c=d.ccy;
  if(!H.length&&!d.guid.length)return `${head('How it landed')}<p class="note">No report with an analysts' figure is on file for ${esc(d.n)}.</p>`;
  const v=H.flatMap(h=>[h.eps,h.consensus_eps]).filter(has),lo=Math.min(...v),hi=Math.max(...v),x=q=>4+(q-lo)/(hi-lo||1)*92;
  const rows=H.map(h=>{const c2=h.result==='in line'?'':h.result==='beat'?'up':'down',a=x(h.eps),b=x(h.consensus_eps);
    return `<div class="rw ld" data-tip="${esc(my(h.quarter_end+'-01')+' quarter, reported '+day(h.reported_on)+': '+fix(h.eps,2)+' against '+fix(h.consensus_eps,2)+' expected. EPS as analysts count it, for a US-listed share.')}"><span class="mo">${mys(h.quarter_end+'-01')}</span><div class="strip"><i style="left:${Math.min(a,b)}%;width:${Math.abs(a-b)}%;height:3px;margin:-1.5px 0;border-radius:0;background:var(${c2==='down'?'--down':'--up'})"></i><i style="left:${b}%;width:2px;height:11px;margin:-5.5px -1px;border-radius:0;background:var(--soft)"></i><i style="left:${a}%;width:9px;height:9px;margin:-4.5px;background:var(${c2==='down'?'--downt':c2?'--upt':'--soft'})"></i></div><span class="f">${fix(h.eps,2)}</span><span class="f ${c2}">${has(h.surprise_pct)?(h.surprise_pct>0?'+':'')+(Math.abs(h.surprise_pct)>=1000?fix(h.surprise_pct/100,0)+'\u00d7':fix(h.surprise_pct,0)+'%'):DASH}</span><span class="f ${tone(h.move)}">${has(h.move)?pct(h.move,1,true):DASH}</span></div>`}).join('');
  const amt=(g,q)=>!has(q)?DASH:g.metric==='EPS'?(SIGN[g.currency||c]||'')+fix(q,2):g.metric==='RevenueGrowth'?fix(q,1)+'%':cash(q,g.currency||c);
  const fine=(g,q)=>has(q)&&!['EPS','RevenueGrowth'].includes(g.metric)&&Math.abs(q)>=1e9&&has(g.prior)&&amt(g,g.prior)===amt(g,g.value)?(SIGN[g.currency||c]||'')+fix(q/1e9,2)+'bn':amt(g,q);
  const G=d.guid.map(g=>{const nm=esc(g.label),w={raised:'up',cut:'down'}[g.direction]||'';
    if(['raised','cut','held'].includes(g.direction))return `<div class="gd" ${g.note?`data-tip="${esc('\u201c'+g.note+'\u201d')}"`:''}><span class="w ${w}">${g.direction}</span><span class="el">${nm}</span><span class="mo" style="margin-left:auto">${g.direction==='held'?amt(g,g.value):`${fine(g,g.prior)} to <b>${fine(g,g.value)}</b>`}</span></div>`;
    if(g.direction==='first reading')return `<div class="gd"><span class="w">guided</span><span class="el">${nm}</span><span class="mo" style="margin-left:auto">${amt(g,g.value)}</span></div>`;
    return `<div class="gd m" data-tip="The newest report has not been read for this figure, so the last one read stands."><span class="w">not re-read</span><span class="el">${nm}</span><span class="mo" style="margin-left:auto">${amt(g,g.prior)}, ${dm(g.prior_as_of||g.as_of)}</span></div>`}).join('');
  const day1=D?`<p class="note" style="margin-top:.35rem">Shares <b class="${tone(D.move)}">${pct(D.move,1,true)}</b> on ${dm(D.session)}${has(D.abnormal)?`, ${fix(Math.abs(D.abnormal)*100,1)} points ${D.abnormal>=0?'ahead of':'behind'} the ${esc(D.benchmark)} fund`:''}${D.timing&&!D.timing.includes('not known')?`. Reported ${esc(D.timing)}`:''}.</p>`:'';
  return `${head('How it landed','EPS against analysts','','land')}<div class="fill">${H.length?`<div class="rw hd ld"><span>Quarter</span><span class="el">expected <b style="color:var(--soft)">|</b> came in <span class="up">\u25cf</span></span><span class="f">EPS</span><span class="f">surprise</span><span class="f">shares</span></div>${rows}`:''}${day1}${G?`<div style="margin-top:.35rem">${G}</div>`:'<p class="note" style="margin-top:.35rem">No company guidance on file.</p>'}</div>`;
}

/* ---- the year so far ---- */
export function year(d){
  const y=d.ytd,c=d.ccy;if(d.clin)return reach(d);
  if(!y)return `${head('The year so far')}<p class="note">No revenue on file.</p>`;
  if(!y.now)return `${head('The year so far')}<p class="note">Only full years are on file for ${esc(d.n)}: ${cash(y.fy.v,c)} in ${y.fy.y}. Its interim revenue has not been read.</p>${guide(d,y.fy.y+1)}`;
  const Y=y.now.y,months=y.now.m==='3M'?3:parseInt(y.now.m),g=d.gpath.filter(r=>r.m==='Revenue'&&r.p==='FY'+Y&&has(r.v)).pop(),fy=y.fy.v,now=y.now.v,ago=y.ago&&y.ago.v;
  const max=Math.max(fy,g?(g.hi||g.v):0,now)*1.02,x=v=>v/max*100;
  const qs=y.qs.length===months/3?y.qs:[now];let acc=0;
  const seg=qs.map((v,i)=>{const s=`<i style="left:${x(acc)}%;width:calc(${x(v)}% - 1.5px);background:${['#3b7a61','#4C9A7A','#62B08F','#7cc7a6'][i+Math.max(0,3-qs.length)]}"></i>`;acc+=v;return s}).join('');
  const left=g?g.v-now:null,lastLeft=has(ago)?fy-ago:null;
  const w={3:'three months',6:'six months',9:'nine months'}[months]||months+' months';
  const R=(l,b,v)=>`<div class="rw" style="grid-template-columns:3.1rem minmax(0,1fr) 4.4rem;border:0;height:1.75rem"><span class="mo s">${l}</span><div class="bar" style="height:.95rem">${b}</div><span class="f"><b>${v}</b></span></div>`;
  return `${head('The year so far',`${w} of ${Y}`,'','year')}${R(Y-1,`<i style="left:0;width:${x(fy)}%;background:#2c4148"></i>${has(ago)?`<i style="left:0;width:${x(ago)}%;background:#48616a"></i>`:''}`,cash(fy,c))}
  ${R(Y,`${seg}${g?`<i style="left:${x(now)}%;width:${x(Math.max(left,0))}%;background:repeating-linear-gradient(135deg,#d9b26b55 0 3px,transparent 3px 7px);border:1px solid #d9b26b88"></i>`:''}`,cash(now,c))}
  <p class="note"><b>${cash(now,c)}</b>${has(ago)&&ago>0?`, <b class="${tone(now-ago)}">${pct(now/ago-1,1,true)}</b> on the same months of ${Y-1}`:''}.${g?` Guidance of ${has(g.lo)&&g.lo!==g.hi?`${cash(g.lo,c)} to ${cash(g.hi,c)}`:cash(g.v,c)} leaves <b>${cash(left,c)}</b> for the rest of the year${has(lastLeft)&&lastLeft>0?`, <b>${pct(left/lastLeft-1,0,true)}</b> on the ${cash(lastLeft,c)} of a year before`:''}.`:''}</p>${guide(d,Y,g)}`;
}
function guide(d,Y,g){
  const c=d.ccy,steps=d.gpath.filter(r=>r.m==='Revenue'&&r.p==='FY'+Y&&has(r.v)),out=[];
  if(steps.length>1)out.push(`<p class="note">Guidance this year: ${steps.map((s,i)=>`<b class="mo">${scale(s.v)[0]}</b> ${MON[+s.d.slice(5,7)-1]}`).join(', ')}.</p>`);
  else if(steps.length&&!g)out.push(`<p class="note">Guidance for ${Y}: <b>${cash(steps[0].v,c)}</b>, read ${dm(steps[0].d)}.</p>`);
  const gr=d.gpath.filter(r=>r.m==='RevenueGrowth'&&r.p==='FY'+Y&&has(r.v)).pop();if(gr)out.push(`<p class="note">Guided growth for ${Y}: <b>${fix(gr.v,1)}%</b>, read ${dm(gr.d)}.</p>`);
  const e=d.eps.find(r=>r.p==='FY'+Y),q=(d.rep.history||[]).filter(h=>h.quarter_end.startsWith(Y+'-'));
  if(e){const s=q.reduce((a,h)=>a+h.eps,0),ok=q.length&&new Set(q.map(h=>h.quarter_end)).size===q.length&&d.ytd?.fy.e.slice(5,7)==='12';
    out.push(`<p class="note" data-tip="EPS as analysts count it, for a US-listed share. ${esc(e.note)} Read ${day(e.d)}.">EPS as analysts count it: ${ok?`<b>${fix(s,2)}</b> in ${q.length===1?'one quarter':['','','two','three','four'][q.length]+' quarters'}, `:''}<b>${fix(e.v,2)}</b> expected for ${Y}.</p>`)}
  return out.join('');
}
/* what the cash reaches, for a company that sells little or nothing */
function reach(d){
  const r=d.run,c=d.ccy,t0=r.cash_as_of?daysOf(r.cash_as_of):null,end=r.cash_out?daysOf(r.cash_out):null;
  if(!has(r.available)||t0===null)return `${head('What the cash reaches')}<p class="note">No cash balance is on file.</p>`;
  if(!end)return `${head('What the cash reaches')}<p class="note"><b>${cash(r.available,c)}</b> at ${day(r.cash_as_of)}. ${r.burn_annual>=0?'Operations brought cash in over the last twelve months, so there is no burn to run it down.':'No cash-out date is worked out.'}</p>`;
  const cats=(r.catalysts_in_runway||[]).map(k=>({...k,d:daysOf((k.expected_date+'-15').slice(0,10))})),far=Math.min(end,t0+365*6),W=300,H=92,x=q=>Math.min((q-t0)/(far-t0),1)*(W-8)+4,y=q=>8+(q-t0)/(end-t0)*(H-26);
  const yrs=[];for(let k=new Date(t0*864e5).getUTCFullYear()+1;daysOf(k+'-01-01')<far;k++)yrs.push(k);
  const span=y(far);
  return `${head('What the cash reaches',`${fix(r.runway_months,0)} months at this burn`,'','reach')}<div style="position:relative;flex:1;min-height:0"><svg viewBox="0 0 ${W} ${H}" preserveAspectRatio="none" style="position:absolute;inset:0;width:100%;height:100%" role="img" aria-label="Cash run down at the current burn, with readouts on the line"><polygon points="4,8 ${x(far)},${span} ${x(far)},${H-18} 4,${H-18}" fill="#4C9A7A" opacity=".2"/><line x1="4" y1="8" x2="${x(far)}" y2="${span}" stroke="#62B08F" stroke-width="2" vector-effect="non-scaling-stroke"/><line x1="4" x2="${W-4}" y1="${H-18}" y2="${H-18}" stroke="#2E4249" vector-effect="non-scaling-stroke"/>${yrs.map(k=>`<line x1="${x(daysOf(k+'-01-01'))}" x2="${x(daysOf(k+'-01-01'))}" y1="4" y2="${H-18}" stroke="#1F2E33" vector-effect="non-scaling-stroke"/>`).join('')}</svg>
  ${yrs.filter(k=>x(daysOf(k+'-01-01'))/W<.9).map(k=>`<span class="mo s m" style="position:absolute;bottom:0;left:${x(daysOf(k+'-01-01'))/W*100}%;padding-left:3px">${k}</span>`).join('')}
  ${cats.filter(k=>k.d>=t0&&k.d<=far).map(k=>`<i data-tip="${esc(k.title+'\nDue '+k.expected_date+(k.date_confidence==='estimated'?', estimated':''))}" style="position:absolute;width:10px;height:10px;margin:-5px;border-radius:50%;background:var(--pipet);box-shadow:0 0 0 2px var(--panel);left:${x(k.d)/W*100}%;top:${y(k.d)/H*100}%"></i>`).join('')}</div>
  <p class="note" style="margin-top:.25rem">Cash of <b>${cash(r.available,c)}</b> falling at <b>${cash(-r.burn_annual,c)}</b> a year runs out about <b>${my(r.cash_out)}</b>. ${r.catalyst_count?`It pays for <b>${r.catalyst_count}</b> dated readout${r.catalyst_count>1?'s':''} <span style="color:var(--pipet)">\u25cf</span>${r.expected_raise?`. Companies like it raise within a year ${pct(r.expected_raise.p_raise_12m,0)} of the time`:''}.`:'No dated readout falls inside it.'}</p>`;
}

/* ---- cash and debt ---- */
export function cashDebt(d,ax){
  const I=d.cash,i=I.inputs||{},c=d.ccy,fy='FY'+String(I.fiscal_year||'').slice(2);
  const six=[[has(I.ebitda)?cash(I.ebitda,c):DASH,'EBITDA, '+fy],[has(I.fcf)?cash(I.fcf,c):DASH,'Free cash flow'],[has(I.net_debt)?cash(Math.abs(I.net_debt),c):DASH,(I.net_debt<0?'Net cash, ':'Net debt, ')+(i.balance_sheet_as_of?mys(i.balance_sheet_as_of):''),i.debt_as_of&&i.debt_as_of!==i.balance_sheet_as_of?`Debt is the newest on file, ${my(i.debt_as_of)}.`:''],[has(I.net_debt_ebitda)&&I.net_debt>0&&I.ebitda>0?fix(I.net_debt_ebitda,1)+'\u00d7':has(I.cash_conversion)?fix(I.cash_conversion,2)+'\u00d7':DASH,has(I.net_debt_ebitda)&&I.net_debt>0&&I.ebitda>0?'of EBITDA':'cash / income']];
  if(d.clin){six.splice(0,2,[cash(i.cash,c),i.balance_sheet_as_of?'Cash, '+mys(i.balance_sheet_as_of):'Cash'],[has(i.total_debt)?cash(i.total_debt,c):'none filed','Total debt']);six.pop()}
  let C=ax?ax.liquid:[],T=ax?ax.debt:[],N=ax?ax.nd:[],E=ax?ax.ends:[];while(E.length&&!has(C[0])&&!has(T[0])){C=C.slice(1);T=T.slice(1);N=N.slice(1);E=E.slice(1)}
  while(E.length&&E.length<6){C=[null,...C];T=[null,...T];N=[null,...N];E=[null,...E]}const first=E.findIndex(Boolean);
  let g='';if(C.some(has)){const n=C.length,hi=Math.max(...C.filter(has),1),lo=Math.max(...T.filter(has),0),H=100,z=6+hi/(hi+lo)*(H-12),y=v=>z-v/(hi+lo)*(H-12);
    g=`<div class="cd" style="position:absolute;inset:.35rem 0 1.15rem"><svg viewBox="0 0 ${n*10} ${H}" preserveAspectRatio="none" style="width:100%;height:100%;display:block">${C.map((v,k)=>has(v)?`<rect x="${k*10+1.6}" width="6.8" y="${y(v)}" height="${Math.max(z-y(v),.6)}" fill="#4C9A7A" opacity="${k===n-1?1:.55}"/>`:'').join('')}${T.map((v,k)=>has(v)?`<rect x="${k*10+1.6}" width="6.8" y="${z}" height="${Math.max(y(-v)-z,.6)}" fill="#C4553B" opacity="${k===n-1?.85:.38}"/>`:'').join('')}<line x1="0" x2="${n*10}" y1="${z}" y2="${z}" stroke="#52686f" vector-effect="non-scaling-stroke"/></svg>${C.map((v,k)=>!E[k]?'':`<b data-tip="${esc(`${my(E[k])}\nCash and investments ${cash(v,c)}\nTotal debt ${has(T[k])?cash(T[k],c):'not filed'}\n${has(N[k])?(N[k]<0?'Net cash ':'Net debt ')+cash(Math.abs(N[k]),c):''}`)}" style="position:absolute;top:0;bottom:0;left:${k/n*100}%;width:${100/n}%"></b>`).join('')}</div>
    <span class="mo s m" style="position:absolute;left:${first/n*100}%;bottom:0">${my(E[first])}</span><span class="mo s" style="position:absolute;right:0;bottom:0">${my(E[n-1])}</span><span class="s" style="position:absolute;left:50%;transform:translateX(-50%);bottom:0;white-space:nowrap"><span class="up">\u25a0</span> <span class="m">cash</span> &nbsp;<span class="down">\u25a0</span> <span class="m">debt</span></span>`}
  const miss=!has(I.ebitda)&&!d.clin?(i.depreciation_amortisation==null?'EBITDA needs depreciation, which this filer does not tag.':'EBITDA needs a line this filer does not tag.'):'';
  return `${head('Cash and debt','','','cash')}<div class="six">${six.map(([v,k,t])=>`<div${t?` data-tip="${t}"`:''}><b>${v}</b><span>${k}</span></div>`).join('')}</div>${miss?`<p class="note">${miss}</p>`:''}<div style="position:relative;flex:1;min-height:0">${g||'<p class="note" style="margin-top:.4rem">No balance sheet on file.</p>'}</div>`;
}

/* ---- against the group ---- */
const MEAS={growth:['Revenue growth',v=>v>=9.995?rate(v):pct(v,v>=1?0:1,true)],gm:['Gross margin',v=>Math.abs(v)>=9.995?rate(v):pct(v,Math.abs(v)>=1?0:1)],rd:['R&D / sales',v=>Math.abs(v)>=9.995?rate(v):pct(v,Math.abs(v)>=1?0:1)],sga:['SG&A / sales',v=>Math.abs(v)>=9.995?rate(v):pct(v,Math.abs(v)>=1?0:1)],nm:['Net margin',v=>Math.abs(v)>=9.995?rate(v):pct(v,Math.abs(v)>=1?0:1)],fcf:['Cash flow margin',v=>Math.abs(v)>=9.995?rate(v):pct(v,Math.abs(v)>=1?0:1)],lev:['Net debt / EBITDA',v=>fix(v,1)+'\u00d7'],
  run:['Runway, months',v=>fix(v,0)],burn:['Burn, a year',v=>cash(v,'USD')],cash:['Cash, latest',v=>cash(v,'USD')],rd_usd:['R&D, last full year',v=>cash(v,'USD')],ga:['SG&A / costs',v=>pct(v,0)]};
export function group(d){
  const P=d.group,name={pharma:'big pharma',biotech:d.clin?'clinical biotechs':'commercial biotechs',cellgene:d.clin?'clinical cell and gene':'commercial cell and gene',other:d.clin?'other clinical':'other commercial'}[d.e||'other'];
  const rows=Object.entries(P.m).map(([k,m])=>{const [n,f]=MEAS[k],v=m.map(a=>a[1]).sort((a,b)=>a-b),q=p=>v[Math.round(p*(v.length-1))],pad=(q(.85)-q(.15))*1.2||1;
    if(v.length<3)return '';const lo=Math.max(v[0],q(.15)-pad),hi=Math.min(v[v.length-1],q(.85)+pad),x=z=>3+Math.max(0,Math.min(1,(z-lo)/(hi-lo||1)))*94,i=m.findIndex(a=>a[0]===d.t);
    return `<div class="rw pr" data-tip="${esc(n+', highest first: '+m.map(a=>a[0]+' '+f(a[1])).join(', '))}"><span class="el">${n}</span><div class="strip">${m.map(a=>a[0]===d.t?'':`<i style="left:${x(a[1])}%"></i>`).join('')}${i>=0?`<i class="me" style="left:${x(m[i][1])}%"></i>`:''}</div><span class="f">${i>=0?f(m[i][1]):DASH}</span><span class="s m f" style="font-family:var(--ui);letter-spacing:0">${i<0?'not on file':i===0?`top of ${v.length}`:i===v.length-1?`last of ${v.length}`:`${ord(i+1)} of ${v.length}`}</span></div>`}).join('');
  return `${head(`Against ${P.n} ${name}`,d.e==='pharma'?'last full year':'','','group')}<div class="fill">${rows||'<p class="note">Too few companies like it to compare.</p>'}</div>`;
}
