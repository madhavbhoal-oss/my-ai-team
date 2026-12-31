// Runs the AI team page outside Claude, with no server.
// Answers come from Google Gemini, using the visitor's own key. The key, chats and
// business details stay in this browser; questions go to Google to be answered.
{
const API='https://generativelanguage.googleapis.com/v1beta/';
const get=(k,d)=>{try{return JSON.parse(localStorage.getItem('aiteam:'+k))??d}catch{return d}};
const put=(k,v)=>localStorage.setItem('aiteam:'+k,JSON.stringify(v));
const drop=k=>localStorage.removeItem('aiteam:'+k);
let key=get('key',''),models=null;

async function google(path,opts={},k=key){
  let r;
  try{r=await fetch(API+path,{...opts,headers:{'x-goog-api-key':k,'Content-Type':'application/json'}})}
  catch(e){throw{code:e.name==='AbortError'?'aborted':'offline'}}
  const j=await r.json().catch(()=>({}));
  if(r.ok)return j;
  const why=JSON.stringify(j.error||''),bad=/API_KEY|api key/i.test(why)||r.status===401||r.status===403;
  throw{code:bad?'bad_key':r.status===429?'rate_limited':'http',status:r.status};
}
// Text "Flash" models this key can use: "latest" names first, then newest.
async function list(k=key){
  const skip=/image|tts|live|audio|preview|exp|computer|robotics|embedding/;
  const {models:all=[]}=await google('models?pageSize=1000',{},k);
  const v=n=>parseFloat(n.match(/^gemini-(\d+(\.\d+)?)/)?.[1]||0),old=n=>n.endsWith('-latest')?0:1,lite=n=>n.includes('lite')?1:0;
  return all.filter(m=>m.supportedGenerationMethods?.includes('generateContent')).map(m=>m.name.replace('models/',''))
    .filter(n=>/^gemini-.*flash/.test(n)&&!skip.test(n)).sort((a,b)=>old(a)-old(b)||v(b)-v(a)||lite(a)-lite(b));
}
async function sample(prompt,{signal,onText,webSearch}={}){
  if(!key){askKey();throw{code:'no_key'}}
  models=models||await list();
  if(!models.length)throw{code:'http'};
  let last;
  for(const search of webSearch?[true,false]:[false]){
    const text=webSearch&&!search?prompt+'\n\nWeb search is not available right now. Do not state current prices or news; say you could not look them up.':prompt;
    for(const m of models.slice(0,search?2:5)){
      try{
        const j=await google(`models/${m}:generateContent`,{method:'POST',signal,body:JSON.stringify({contents:[{role:'user',parts:[{text}]}],generationConfig:{maxOutputTokens:8192},...(search?{tools:[{google_search:{}}]}:{})})});
        const c=j.candidates?.[0],out=(c?.content?.parts||[]).filter(p=>!p.thought).map(p=>p.text||'').join('').trim();
        if(!out){last={code:'empty'};continue}
        if(!search)models=[m,...models.filter(x=>x!==m)];
        const g=c.groundingMetadata||{};
        const sources=[...(g.groundingChunks||[]).filter(x=>x.web?.uri).map(x=>({url:x.web.uri,title:x.web.title})),
          ...(g.webSearchQueries||[]).slice(0,3).map(q=>({url:'https://www.google.com/search?q='+encodeURIComponent(q),title:'Google: '+q}))];
        onText?.({text:out});
        return{text:out,truncated:c.finishReason==='MAX_TOKENS',sources};
      }catch(e){last=e;if(e.code==='bad_key'){askKey('Google did not accept this key. Check it, or create a new one.');throw e}if(e.code==='aborted'||e.code==='offline')throw e}
    }
  }
  throw last;
}
sample.limits=async()=>({webSearch:true});

// Saved chats and business details
const snap=(p,d)=>({id:p.split('/').pop(),exists:p in d,data:()=>d[p]});
const db={
  doc:p=>({get:async()=>snap(p,get('data',{})),set:async v=>{const d=get('data',{});d[p]=v;put('data',d)},delete:async()=>{const d=get('data',{});delete d[p];put('data',d)}}),
  collection:c=>{let o,n=Infinity;const q={orderBy:(f,dir)=>(o=[f,dir==='desc'?-1:1],q),limit:x=>(n=x,q),get:async()=>{const d=get('data',{}),k=Object.keys(d).filter(p=>p.startsWith(c+'/'));if(o)k.sort((a,b)=>(d[a][o[0]]-d[b][o[0]])*o[1]);return{docs:k.slice(0,n).map(p=>snap(p,d))}}};return q}};

// Reading aloud, with the voices this device has
let tts=null;
if('speechSynthesis' in window){
  const S=speechSynthesis,PITCH={buttery:1,airy:1.25,rounded:.75,glassy:1.1},cbs=[];let waiting=0,run=0;
  const tell=state=>cbs.forEach(f=>f({state}));
  const say=ls=>Promise.all(ls.map(({text,voice})=>new Promise(res=>{
    const u=new SpeechSynthesisUtterance(text),me=run;u.pitch=PITCH[voice]||1;
    const vs=S.getVoices().filter(v=>v.lang.split('-')[0]===(navigator.language||'en').split('-')[0]);
    if(vs.length)u.voice=vs[Object.keys(PITCH).indexOf(voice)%vs.length]||vs[0];
    waiting++;tell('speaking');
    u.onend=u.onerror=()=>{res();if(me===run&&--waiting===0)tell('idle')};S.speak(u)})));
  const stop=()=>{run++;waiting=0;S.cancel();tell('idle')};
  tts={add:say,speak:ls=>{stop();return say(ls)},stop,onState:f=>cbs.push(f)};
}
// Talking instead of typing, where the browser offers it
let dictation=null;const SR=window.SpeechRecognition||window.webkitSpeechRecognition;
if(SR){
  let r,part=()=>{},fin=()=>{},st=()=>{};
  dictation={onPartial:f=>part=f,onFinal:f=>fin=f,onState:f=>st=f,stop:async()=>r?.stop(),
    start:async()=>{r=new SR();r.continuous=true;r.interimResults=true;r.lang=navigator.language;
      r.onstart=()=>st({state:'listening'});r.onend=()=>st({state:'idle'});
      r.onresult=e=>{let live='';for(let i=e.resultIndex;i<e.results.length;i++){const t=e.results[i][0].transcript;e.results[i].isFinal?fin({text:t}):live+=t}if(live)part({text:live})};
      r.start()}};
}
const caps={sample,db,user:{id:async()=>'me'},tts,dictation};
window.claude={use:async n=>caps[n]||null};

// Key window
const $=i=>document.getElementById(i);
const show=()=>{$('nokey').hidden=!!key;$('kd').hidden=!key};
function askKey(msg=''){$('ks').textContent=msg;$('ki').value='';if(!$('kdlg').open)$('kdlg').showModal()}
document.addEventListener('DOMContentLoaded',()=>{
  show();$('key').onclick=$('nokey').onclick=()=>askKey();$('kx').onclick=()=>$('kdlg').close();
  $('kd').onclick=()=>{key='';models=null;drop('key');show();$('kdlg').close()};
  $('kf').onsubmit=async e=>{e.preventDefault();const k=$('ki').value.trim();
    if(!/^[\x21-\x7e]+$/.test(k)){$('ks').textContent='That does not look like a key.';return}
    $('kb').disabled=true;$('ks').textContent='Checking…';
    try{const m=await list(k);if(!m.length)throw{code:'http'};models=m;key=k;
      try{put('key',k);$('kdlg').close()}catch{$('ks').textContent='The key works, but this browser will forget it when you close the page.'}$('ki').value='';show()}
    catch(x){$('ks').textContent=x.code==='bad_key'?'Google did not accept this key. Copy it again.':x.code==='offline'?'No connection to Google. Try again.':'Google could not check the key. Try again soon.'}
    $('kb').disabled=false}});
}
