function model(labels,types,regions,employers){
 const allowed={category:new Set(Object.keys(labels)),type:new Set(Object.keys(types)),country:new Set(regions.filter(v=>/^[A-Z]{2}$/.test(v))),region:new Set(regions.filter(v=>!/^[A-Z]{2}$/.test(v))),employer:new Set(employers)};
 const order=['q','employer','category','country','region','type'];
 function parse(search){
  const params=new URLSearchParams(search),state={},warnings=[];
  for(const key of order){
   const values=params.getAll(key); if(!values.length)continue;
   if(values.length!==1){warnings.push(key);continue}
   const v=values[0].trim();if(!v)continue;
   if(key==='q'){if(v.length<=80&&!/[\x00-\x1f\x7f]/.test(v))state.q=v;else warnings.push(key)}
   else if(allowed[key].has(v))state[key]=v;else warnings.push(key);
  }
  if(state.country&&state.region){delete state.region;warnings.push('region')}
  return {state,warnings};
 }
 const serialize=state=>new URLSearchParams(order.filter(k=>state[k]).map(k=>[k,state[k]])).toString();
 return {parse,serialize,labels,types};
}
function attach(fields,filter,config){
 const byName=Object.fromEntries(fields.map(f=>[f.name,f]));
 const m=model(config.categories,config.types,Array.from(byName.region.options,o=>o.value).filter(Boolean),Array.from(byName.employer.options,o=>o.value).filter(Boolean));
 const categoryCode=Object.fromEntries(Object.entries(config.categories).map(([id,text])=>[text[0],id]));
 const typeCode=Object.fromEntries(Object.entries(config.types).map(([id,text])=>[text,id]));
 const status=document.querySelector('#share-status');
 function readFields(){
  const state={q:byName.title.value.trim(),employer:byName.employer.value,category:categoryCode[byName.category.value],type:typeCode[byName.type.value]};
  if(byName.region.value)state[/^[A-Z]{2}$/.test(byName.region.value)?'country':'region']=byName.region.value;
  return m.parse(m.serialize(state)).state;
 }
 function apply(){
  const {state,warnings}=m.parse(location.search);
  byName.title.value=state.q??'';byName.employer.value=state.employer??'';
  for(const [field,value] of [['category',config.categories[state.category]?.[0]],['type',config.types[state.type]]]){
   if(value&&!Array.from(byName[field].options,o=>o.value).includes(value))byName[field].add(new Option(value,value));
  }
  byName.category.value=config.categories[state.category]?.[0]??'';
  byName.type.value=config.types[state.type]??'';byName.region.value=state.country??state.region??'';
  if(Object.keys(state).some(k=>k!=='q'))document.querySelector('#toggle').setAttribute('aria-expanded','true');
  status.textContent=warnings.length?'Neki filtri u poveznici nisu prepoznati. Prikazujemo preostale odabrane filtre.':'';
 }
 let timer;
 function sync(){
  const query=m.serialize(readFields());const path=location.pathname+(query?'?'+query:'');
  if(path!==location.pathname+location.search)history.pushState(null,'',path);
 }
 fields.forEach(f=>f.addEventListener('input',()=>{filter();clearTimeout(timer);if(f.name==='title')timer=setTimeout(sync,350);else sync()}));
 addEventListener('popstate',()=>{clearTimeout(timer);apply();filter()});
 document.querySelector('#clear').addEventListener('click',()=>{clearTimeout(timer);sync();status.textContent=''});
 document.querySelector('#share-link').onclick=async()=>{
  clearTimeout(timer);sync();const link=location.origin+location.pathname+(m.serialize(readFields())?'?'+m.serialize(readFields()):'');
  try{await navigator.clipboard.writeText(link);status.textContent='Poveznica je kopirana.'}
  catch{const box=document.querySelector('#share-fallback');box.hidden=false;box.value=link;box.focus();box.select();status.textContent='Kopirajte označenu poveznicu.'}
 };
 apply();return {readFields,model:m};
}
