// Instantiated only when there are more than 40 public vacancies.
{
 const pages=__PARTS__,total=Number(document.querySelector('.job-total').textContent)
 const fields=[...document.querySelectorAll('.filters [name]')]
 const root=document.querySelector('.jobs'),toggle=document.querySelector('#toggle')
 const clear=document.querySelector('#clear'),empty=document.querySelector('#no-jobs')
 const counter=document.querySelector('#count')
 const first=[...root.querySelectorAll('.vacancy')]
 const fold=s=>s.trim().toLocaleLowerCase('hr').normalize('NFD').replace(/\p{M}/gu,'').replaceAll('đ','d')
 const match=d=>fields.every(f=>!f.value||(f.name==='title'?fold(d.title).includes(fold(f.value)):d[f.name]===f.value))
 let generation=0,part=0,busy=false,shown=0,controller,timer
 toggle.onclick=()=>toggle.setAttribute('aria-expanded',String(toggle.getAttribute('aria-expanded')!=='true'))
 function entry(row){
  const [title,employer,category,region,type,note,source,url,end]=row
  if(end&&end*1000<=Date.now())return null
  if(!match({title,employer,category,region,type}))return null
  if(!/^https:\/\/[a-z0-9.-]+\/remote-jobs\/[a-zA-Z0-9_/-]+$/.test(url)||!__HOSTS__.includes(new URL(url).hostname))throw Error()
  const e=window.joblyTemplate.cloneNode(true)
  Object.assign(e.dataset,{title,employer,category,region,type})
  e.hidden=false
  e.querySelector('strong').textContent=employer+' · '+category
  e.querySelector('h3 a').textContent=title+'\u00a0↗'
  e.querySelector('small').textContent=['Remote',region,type,note,'Izvor: '+source].filter(Boolean).join(' · ')
  e.querySelectorAll('a').forEach(a=>a.href=url)
  e.querySelector('.apply').setAttribute('aria-label','Oglas za '+title+' na '+source)
  return e
 }
 function report(){
  counter.textContent=shown+' od '+total+' oglasa'
  empty.hidden=shown>0||part<pages.length
 }
 async function load(){
  if(busy||part>=pages.length)return
  const g=generation
  busy=true
  try{
   do{
    const response=await fetch('./'+pages[part],{signal:controller.signal})
    if(!response.ok)throw Error()
    const rows=await response.json()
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
  first.forEach(e=>{e.hidden=!match(e.dataset);if(!e.hidden)shown++})
  report()
  if(!clear.hidden||root.getBoundingClientRect().bottom<innerHeight+400)timer=setTimeout(load,250)
 }
 addEventListener('scroll',()=>{if(root.getBoundingClientRect().bottom<innerHeight+400)load()},{passive:true})
 clear.onclick=()=>{fields.forEach(f=>f.value='');filter();fields[0].focus()}
 fields.forEach(f=>f.addEventListener('input',filter))
 filter()
}
