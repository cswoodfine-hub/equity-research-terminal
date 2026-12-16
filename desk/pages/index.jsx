import Head from 'next/head'
import {useEffect, useState, useRef} from 'react'
import {useQuery, useQueries, useQueryClient} from '@tanstack/react-query'

const num = (v,d=2) => Number.isFinite(v) ? v.toLocaleString('en-US',{minimumFractionDigits:d,maximumFractionDigits:d}) : '—'
const money = v => Number.isFinite(v) ? '$'+num(v) : '—'
const pct = (v,sign=false) => Number.isFinite(v) ? (sign&&v>0?'+':'')+num(v*100,1)+'%' : '—'
const tone = v => v>0?'up':v<0?'down':''
const date = v => v ? String(v).slice(0,10) : '—'
const titles = ['Key insights','Forecast']
async function get(path, signal){
  const res = await fetch('/desk/api/'+path,{signal,cache:'no-store'})
  if(!res.ok) throw Error(String(res.status))
  return res.json()
}

function Picker({list,select,current}){
  const [open,setOpen]=useState(false),[q,setQ]=useState('')
  const ref=useRef()
  const matches=list.filter(c=>(c.ticker+' '+c.name).toLowerCase().includes(q.trim().toLowerCase()))
  function choose(t){if(t)select(t);setOpen(false);setQ('');ref.current.blur()}
  useEffect(()=>{
    function key(e){if((e.metaKey||e.ctrlKey)&&e.key==='k'){e.preventDefault();ref.current.focus()}}
    document.addEventListener('keydown',key);return ()=>document.removeEventListener('keydown',key)
  },[])
  return <div className="picker" onBlur={e=>{if(!e.currentTarget.contains(e.relatedTarget)){setOpen(false);setQ('')}}}>
    <svg width="19" height="19" viewBox="0 0 24 24" stroke="currentColor" fill="none" strokeWidth="2"><circle cx="10" cy="10" r="6"/><path d="M15 15l6 6"/></svg>
    <input aria-label="Search companies" ref={ref} placeholder="Search company or ticker" value={q} onFocus={()=>setOpen(true)} onChange={e=>setQ(e.target.value)} onKeyDown={e=>{if(e.key==='Escape')choose();if(e.key==='Enter')choose(matches[0]?.ticker)}}/>
    <kbd>⌘ K</kbd>
    {open&&<div className="menu">{matches.length?matches.map(c=><button key={c.ticker} aria-pressed={current===c.ticker} onClick={()=>choose(c.ticker)}><b>{c.ticker}</b>{c.name}</button>):<p>No matching companies</p>}</div>}
  </div>
}

function Options({values,value,set,label}){
  return <div className="opts" role="group" aria-label={label}>{values.map(v=><button key={v} aria-pressed={value===v} onClick={()=>set(v)}>{v}</button>)}</div>
}
function Metric({title,value,sub,style}){
  return <div className="metric"><span>{title}</span><strong className={style}>{value}</strong><small>{sub}</small></div>
}
function Missing({query,children}){
  return <div className="missing">{query?.isError?<button onClick={()=>query.refetch()}>Data unavailable · Retry</button>:query?.isPending?'Awaiting current data':children||'No data reported'}</div>
}

function Price({points,unit}){
  const [range,set]=useState('1Y'), [hover,point]=useState(null)
  const row=points.slice(-({'1M':22,'3M':64,'6M':126,'1Y':252,'5Y':1260}[range]))
  if(row.length<2)return <Missing>Insufficient price history</Missing>
  const ys=row.map(p=>p.close),min=Math.min(...ys),max=Math.max(...ys),pad=(max-min||1)*.09
  const x=i=>12+700*i/(row.length-1), y=v=>218-210*(v-min+pad)/(max-min+2*pad)
  const path=ys.map((v,i)=>(i?'L':'M')+x(i).toFixed(1)+' '+y(v).toFixed(1)).join('')
  const i=Math.min(hover??ys.length-1,ys.length-1), move=ys[0]?ys.at(-1)/ys[0]-1:null
  return <>
    <div className="heading"><h2>Share price <small>{unit}</small></h2><Options label="Price range" values={['1M','3M','6M','1Y','5Y']} value={range} set={v=>{point(null);set(v)}}/></div>
    <div className="detail"><b>{num(ys[i])}</b> {date(row[i].as_of)} <span className={tone(move)}>{range} {pct(move,true)}</span></div>
    <svg className="chart" viewBox="0 0 800 258" role="img" aria-label={range+' share price history'} onPointerLeave={()=>point(null)} onPointerMove={e=>{const r=e.currentTarget.getBoundingClientRect();point(Math.max(0,Math.round(((e.clientX-r.left)/r.width*800-12)/700*(row.length-1))))}}>
      <defs><linearGradient id="fade" x2="0" y2="1"><stop stopColor="#49dfbf" stopOpacity=".26"/><stop offset="1" stopColor="#49dfbf" stopOpacity="0"/></linearGradient></defs>
      {[0,1,2,3,4].map(j=>{let v=min-pad+(max-min+2*pad)*j/4;return <g key={j}><path d={'M12 '+y(v)+'H718'} stroke="var(--rule)" strokeDasharray="4 5"/><text x="794" y={y(v)+5} textAnchor="end">{num(v,max>100?0:2)}</text><text x={x(j*(ys.length-1)/4)} y="248" textAnchor={j===0?'start':j===4?'end':'middle'}>{date(row[Math.round(j*(ys.length-1)/4)].as_of).slice(range==='1M'?5:0,range==='1M'?10:7)}</text></g>})}
      <path d={path+'L712 218H12Z'} fill="url(#fade)"/><path d={path} stroke="var(--mint)" fill="none" strokeWidth="2.4" strokeLinejoin="round"/>
      {hover!=null&&<path d={'M'+x(i)+' 5V218'} stroke="#8394aa" strokeDasharray="3 4"/>}
      <circle cx={x(i)} cy={y(ys[i])} r="5" fill="var(--mint)" stroke="#0f1925" strokeWidth="2"/>
    </svg>
  </>
}

function Components({board,query}){
  const rows=(board?.value?.source||[]).filter(r=>Number.isFinite(r.per_share)).sort((a,b)=>Math.abs(b.per_share)-Math.abs(a.per_share))
  const [all,expand]=useState(false)
  return <><div className="heading"><h2>Value drivers</h2><small>USD / share</small></div>
    {rows.length?(all?rows:rows.slice(0,5)).map(r=><div className="driver" key={r.label}><div>{r.label}<b>{money(r.per_share)}</b></div><div className="track"><div style={{width:pct(Math.abs(r.per_share)/(Math.abs(rows[0].per_share)||1)),background:r.per_share<0?'var(--pink)':'var(--blue)'}}/></div></div>):<Missing query={query}>{board?.reason}</Missing>}
    {rows.length>5&&<button className="link" onClick={()=>expand(!all)}>{all?'Show less ↑':'All '+rows.length+' components ↓'}</button>}</>
}

function Insights({points,prices,unit,board,forecast,news,rating}){
  const gates=(board?.assets||[]).filter(a=>a.next_date&&date(a.next_date)>=new Date().toISOString().slice(0,10)).sort((a,b)=>a.next_date.localeCompare(b.next_date)).slice(0,5)
  return <div className="grid">
    <article>{points.length?<Price points={points} unit={unit}/>:<Missing query={prices}/>}</article>
    <article><Components board={board} query={forecast}/></article>
    <article><div className="heading"><h2>Company pulse</h2><small>Latest coverage</small></div>
      {news.data?.news?.length?news.data.news.slice(0,6).map((n,i)=><a key={i} className="story" href={/^https?:\/\//i.test(n.url)?n.url:undefined} target="_blank" rel="noreferrer"><small>{date(n.published_at)}<em>{n.source}</em></small><span>{n.title}</span><i>↗</i></a>):<Missing query={news}/>}
    </article>
    <article><div className="heading"><h2>Upcoming milestones</h2><small>Modelled assets</small></div>
      {gates.length?gates.map(a=><div className="gate" key={a.asset_id}><small>{date(a.next_date)}</small><div><b>{a.name}</b><small>{a.next_label}</small></div></div>):<Missing query={forecast}>No upcoming dates in this model</Missing>}
      {rating.basis&&<details><summary>Valuation methodology</summary><p>{rating.basis}</p></details>}
    </article>
  </div>
}

const measures={'Revenue':'revenue','Operating profit':'operating_profit','Free cash flow':'free_cash_flow'}
function Forecast({board:b,query}){
  const [metric,set]=useState('Revenue'),[mode,scenario]=useState('Risk-weighted'),[focus,pick]=useState(null)
  if(!b?.ok)return <article><h2>Forecast</h2><Missing query={query}>{b?.reason||'No forecast available for this company'}</Missing></article>
  const key=measures[metric], assets=b.assets||[], chosen=assets.find(a=>a.asset_id===focus)
  const history=chosen?chosen.reported:b.reported?.[key], model=b[mode==='Risk-weighted'?'weighted':'success'].company[key]
  const rows=[...b.years.reported.slice(-4).map(year=>({year,v:history?.[year]})),...b.years.forecast.slice(0,10).map(year=>{
    const n=chosen?.series?.revenue?.[chosen.years.indexOf(year)]
    return {year,estimate:true,v:chosen?(n==null?null:n*(mode==='Risk-weighted'?chosen.pos:1)):model?.[year]}
  })]
  const scale=Math.max(1,...rows.map(r=>Math.abs(r.v||0))), negative=rows.some(r=>r.v<0)
  return <>
    <article><div className="heading"><h2>{chosen?chosen.name+' · Revenue':'Company forecast'} <small>{b.currency||'USD'} m</small></h2>
      <Options label="Scenario" values={['Risk-weighted','All succeed']} value={mode} set={scenario}/></div>
      <div className="heading">{chosen?<button className="link" onClick={()=>pick(null)}>← Company forecast</button>:<Options label="Measure" values={Object.keys(measures)} value={metric} set={set}/>}<small><i className="dot blue"/>Reported　<i className="dot"/>Forecast</small></div>
      <div className="scroll"><div className="bars">{rows.map(r=><div className="bar" key={r.year}><b>{num(r.v,0)}</b><div className="axis"><div style={{background:r.estimate?'var(--mint)':'var(--blue)',height:pct(Math.abs(r.v||0)/scale*(negative?.5:1)),bottom:negative?(r.v<0?undefined:'50%'):0,top:r.v<0?'50%':undefined}}/></div><small>{r.year}{r.estimate?'E':''}</small></div>)}</div></div>
      <small>{chosen?'Asset forecast uses the modelled probability of success in the risk-weighted scenario.':b.basis?.[key]||'Forecast includes modelled products and assumed launches.'}</small>
    </article>
    <article><div className="heading"><h2>Asset forecasts</h2><small>{assets.filter(a=>a.counted).length} counted · Select an asset for revenue</small></div>
    <div className="scroll"><table><thead><tr>{['Asset','Group','Probability','Peak year','LOE','USD / share'].map(h=><th key={h}>{h}</th>)}</tr></thead><tbody>{assets.map(a=><tr key={a.asset_id} className={a===chosen?'chosen':''}><td><button onClick={()=>{pick(a===chosen?null:a.asset_id);window.scrollTo(0,0)}}>{a.name}</button></td><td>{a.counted?a.kind:'Excluded'}</td><td>{pct(a.pos)}</td><td>{a.peak_year||'—'}</td><td>{a.loe_year||'—'}</td><td>{a.counted?money(a.per_share):'—'}</td></tr>)}</tbody></table></div></article>
  </>
}

export default function Desk(){
  const [symbol,choose]=useState('LLY'),[tab,show]=useState(0),client=useQueryClient()
  const list=useQuery({queryKey:['companies'],queryFn:({signal})=>get('companies',signal),staleTime:60000})
  const rev=useQuery({queryKey:['revision'],queryFn:({signal})=>get('revision',signal),refetchInterval:30000,staleTime:15000})
  const v=rev.data?.revision,company=list.data?.find(c=>c.ticker===symbol)
  useEffect(()=>{
    function sync(){const url=new URL(location.href);choose(url.searchParams.get('ticker')?.toUpperCase()||'LLY');show(url.hash==='#forecast'?1:0)}
    sync();window.addEventListener('popstate',sync);return ()=>window.removeEventListener('popstate',sync)
  },[])
  function change(t,i){if(t===symbol&&i===tab)return;history.pushState(null,'','?ticker='+encodeURIComponent(t)+(i?'#forecast':''));choose(t);show(i)}
  const queries=useQueries({queries:['prices','news','valuation','forecast'].map(name=>({
    queryKey:['desk',symbol,v,name],enabled:!!company&&!!v,
    queryFn:async({signal})=>{try{return await get(encodeURIComponent(symbol)+'/'+name+'?v='+v,signal)}
      catch(e){if(e.message==='409')client.invalidateQueries({queryKey:['revision']});throw e}}
  }))})
  const [prices,news,fair,forecast]=queries, points=(prices.data?.points||[]).filter(p=>Number.isFinite(p.close))
  const board=forecast.data,rating=fair.data?.rating||{},last=points.at(-1),prev=points.at(-2),day=prev?.close?last.close/prev.close-1:null
  const unit=prices.data?.currency||'USD',value=fair.data?.equity_per_share??board?.strip?.value
  return <>
    <Head><title>{symbol} · {titles[tab]} · Novatalis</title><meta name="viewport" content="width=device-width, initial-scale=1"/></Head>
    <header><div className="shell top">
      <div className="brand"><svg width="30" height="28" viewBox="0 0 30 28" fill="currentColor"><path d="M1 26V2h5l13 17v7L6 10v16zM12 2h6l6 8V2h5v24h-5V18z"/></svg>NOVATALIS</div>
      <Picker list={list.data||[]} current={symbol} select={t=>change(t,tab)}/>
      <a className="classic" href={'/?ticker='+encodeURIComponent(symbol)}>Full terminal ↗</a>
    </div></header>
    <main className="shell">
      <div className="identity"><div><small>{company?.primary_exchange}　{company?.country}</small><h1>{company?.name||symbol} <span>{symbol}</span></h1></div>
      <button className="refresh" onClick={()=>{rev.refetch();list.refetch();client.invalidateQueries({queryKey:['desk',symbol,v]})}}>↻　Refresh</button></div>
      <nav>{titles.map((t,i)=><button key={t} aria-pressed={tab===i} onClick={()=>change(symbol,i)}>{t}</button>)}<small>{last?'Close · '+date(last.as_of):''}</small></nav>
      {list.isError||rev.isError?<p role="alert">Connection interrupted. Refresh to reconnect.</p>:list.data&&!company?<p>Company unavailable. Choose another ticker.</p>:null}
      <div className="metrics">
        <Metric title={'Last close · '+unit} value={num(last?.close)} sub={<span className={tone(day)}>{pct(day,true)} daily</span>}/>
        <Metric title="Fair value today" value={money(value)} sub="Sum of the parts"/>
        <Metric title="12-month value" value={money(rating.forward_12m)} sub={<span className={tone(rating.upside_12m)}>{pct(rating.upside_12m,true)} vs close</span>}/>
        <Metric title="Model rating" value={rating.rating||'—'} style={tone(rating.upside_12m)} sub={rating.forward_low!=null?money(rating.forward_low)+' – '+money(rating.forward_high):'12-month range'}/>
      </div>
      {fair.isError?<Missing query={fair}/>:fair.data?.reason&&<p>{fair.data.reason}</p>}
      <div key={symbol+v}>
        <section hidden={tab!==0}><Insights {...{points,prices,unit,board,forecast,news,rating}}/></section>
        <section hidden={tab!==1}><Forecast board={board} query={forecast}/></section>
      </div>
    </main>
  </>
}
