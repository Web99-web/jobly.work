__SHARE_JS__
// First page is server-rendered. Additional pages are loaded on demand.
{
 const routes=__ROUTES__;
 const dates=__DATES__,now=Date.now()
 const pages=__PARTS__,total=dates.filter(end=>!end||end>now).length
 document.querySelector('.job-total').textContent=total
 const [geo,regions]=__GEO__,select=document.querySelector('[name=region]')
 const names=new Intl.DisplayNames(['hr'],{type:'region'})
 function options(label,entries){
  const group=document.createElement('optgroup')
  group.label=label
  for(const [code,name] of entries.sort((a,b)=>a[1].localeCompare(b[1],'hr')))group.append(new Option(name,code))
  select.append(group)
 }
 options('Države · moguća dostupnost',[...new Set(Object.values(geo).flat())].map(c=>[c,c==='US'?'SAD':names.of(c)]))
 options('Regije izvora',Object.entries(regions))
 select.append(new Option('Potrebna provjera lokacije','?'))
 const status=document.querySelector('[data-offers]')
 const url='https://raw.githubusercontent.com/Web99-web/jobly.work/codex/remote-status/status.json'
 fetch(url,{referrerPolicy:'no-referrer',credentials:'omit',cache:'no-cache'}).then(r=>r.json()).then(data=>{
   if(data.offers!==status.dataset.offers)return
   const fmt=new Intl.DateTimeFormat('hr-HR',{timeZone:'Europe/Zagreb',day:'numeric',month:'numeric',year:'numeric'})
   const at=data.checked.map(Date.parse)
   if(at.length!==2||!at.every(t=>Number.isFinite(t)&&t<=Date.now()+300000))return
   status.textContent='Provjereno '+fmt.format(Math.min(...at))+' · Promjena ponude '+status.textContent.split(' · Promjena ponude ')[1]
   status.title='We Work Remotely '+fmt.format(at[0])+' · Remotive '+fmt.format(at[1])
 }).catch(()=>{})
 const fields=[...document.querySelectorAll('.filters [name]')]
 const root=document.querySelector('.jobs'),toggle=document.querySelector('#toggle')
 const clear=document.querySelector('#clear'),empty=document.querySelector('#no-jobs')
 const counter=document.querySelector('#count')
 const first=[...root.querySelectorAll('.vacancy')]
 const template=first[0]?.cloneNode(true)||document.createElement('article')
 if(!first.length){template.className='vacancy';template.innerHTML='<div><strong></strong><h3><a lang="en"></a></h3><small></small></div><a class="apply"></a>'}
 first.forEach((card,i)=>{if(dates[i]&&dates[i]<=now)card.remove()})
 function available(value,places){
   const list=places?places.split(','):[]
   return value==='?'?!list.length:list.some(k=>k===value||geo[k]?.includes(value))
 }
 const fold=s=>s.trim().toLocaleLowerCase('hr').normalize('NFD').replace(/\p{M}/gu,'').replaceAll('đ','d')
 const match=d=>fields.every(f=>!f.value||(f.name==='region'?available(f.value,d.places):f.name==='title'?fold(d.title).includes(fold(f.value)):d[f.name]===f.value))
 const cache=new Map()
 let generation=0,part=0,busy=false,shown=0,controller,timer
 toggle.onclick=()=>toggle.setAttribute('aria-expanded',String(toggle.getAttribute('aria-expanded')!=='true'))
 function entry(row){
  const [title,employer,category,region,type,note,source,url,end,codes]=row
  const places=codes.join(",")
  if(end&&end*1000<=Date.now())return null
  if(!match({title,employer,category,region,type,places}))return null
  if(!/^https:\/\/[a-z0-9.-]+\/remote-jobs\/[a-zA-Z0-9_/-]+$/.test(url)||!__HOSTS__.includes(new URL(url).hostname))throw Error()
  const e=template.cloneNode(true)
  Object.assign(e.dataset,{title,employer,category,region,type,places})
  e.hidden=false
  e.querySelector('strong').textContent=employer+' · '+category
  e.querySelector('h3 a').textContent=title+'\u00a0↗'
  e.querySelector('small').textContent=['Remote',region,type,note,'Izvor: '+source].filter(Boolean).join(' · ')
  e.querySelectorAll('a').forEach(a=>{a.href=routes[url]||url;if(routes[url])a.removeAttribute('target');else{a.target='_blank';a.rel='noopener'}})
  if(routes[url]){e.querySelector('h3 a').textContent=title;e.querySelector('.apply').textContent='Detalji oglasa'}
  e.querySelector('.apply').setAttribute('aria-label','Oglas za '+title+' na '+source)
  return e
 }
 function report(){
  counter.textContent=clear.hidden?total+' aktualnih oglasa':(part<pages.length?'Pretraživanje…':shown+' od '+total+' oglasa')
  empty.hidden=shown>0||part<pages.length
 }
 async function load(){
  if(busy||part>=pages.length)return
  const g=generation
  busy=true
  try{
   do{
    const file=pages[part]
    let rows=cache.get(file)
    if(!rows){
    const response=await fetch('./'+pages[part],{signal:controller.signal})
    if(!response.ok)throw Error()
    rows=await response.json()
    cache.set(file,rows)
    }
    if(g!==generation)return
    const list=rows.map(entry).filter(Boolean)
    root.append(...list)
    shown+=list.length
    part++
    report()
   }while(part<pages.length&&(fields.some(f=>f.value)||root.getBoundingClientRect().bottom<innerHeight+400))
  }catch(e){
   if(g===generation)counter.textContent='Nije moguće učitati sve oglase. Ponovite pretragu.'
  }finally{if(g===generation)busy=false}
 }
 function filter(){
  clearTimeout(timer)
  generation++
  controller?.abort()
  controller=new AbortController()
  part=shown=0
  busy=false
  const n=fields.slice(1).filter(f=>f.value).length
  toggle.textContent=n?'Filtri ('+n+')':'Filtri'
  clear.hidden=!fields.some(f=>f.value)
  root.querySelectorAll('.vacancy').forEach(e=>{if(!first.includes(e))e.remove()})
  first.filter(e=>e.isConnected).forEach(e=>{e.hidden=!match(e.dataset);if(!e.hidden)shown++})
  report()
  if(!clear.hidden||root.getBoundingClientRect().bottom<innerHeight+400)timer=setTimeout(load,250)
 }
 addEventListener('scroll',()=>{if(root.getBoundingClientRect().bottom<innerHeight+400)load()},{passive:true})
 clear.onclick=()=>{fields.forEach(f=>f.value='');filter();fields[0].focus()}
 attach(fields,filter,__SHARE_CONFIG__)
 if(location.search)document.querySelector('meta[name=robots]').content='noindex,follow'
 filter()
}
