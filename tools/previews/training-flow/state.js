// Synthetic session only. No product API, credentials, or personal data.
export const initial=()=>({version:1,scenario:'focus',status:'idle',logs:[],draft:'',videos:Array(4).fill('none'),homework:'draft',completion:null,rest:null});
export function restRemaining(s,now=Date.now()){
  if(!s.rest)return 0;
  return Math.max(0,Math.min(s.rest.totalMs,s.rest.frozenMs??(s.rest.deadline-now)));
}
export function restClock(ms){
  const seconds=Math.max(0,Math.ceil(ms/1000));
  return `${String(Math.floor(seconds/60)).padStart(2,'0')}:${String(seconds%60).padStart(2,'0')}`;
}
export function restore(raw){
  try{
    const s=JSON.parse(raw);
    if(s?.version!==1||!['idle','active','paused','finished'].includes(s.status)||!Array.isArray(s.logs)||s.logs.length>8||!Array.isArray(s.videos)||s.videos.length!==4||!s.videos.every(v=>['none','good','unclear','uploading','error'].includes(v))||!['draft','queued','error','needs_input','ready'].includes(s.homework)||typeof s.draft!=='string')return initial();
    if(!s.logs.every(l=>['completed','skipped'].includes(l.status)&&((l.status==='completed'&&Number.isFinite(l.value)&&l.value>=0&&l.value<=600)||(l.status==='skipped'&&l.value===null&&typeof l.reason==='string'))))return initial();
    s.scenario=s.scenario==='progression'?'progression':'focus';
    const r=s.rest;
    const validRest=r&&Number.isFinite(r.totalMs)&&r.totalMs>0&&(
      s.status==='active'&&Number.isFinite(r.deadline)&&r.deadline>0&&r.frozenMs===null||
      s.status==='paused'&&r.deadline===null&&Number.isFinite(r.frozenMs)&&r.frozenMs>0&&r.frozenMs<=r.totalMs);
    s.rest=validRest?{deadline:r.deadline,totalMs:r.totalMs,frozenMs:r.frozenMs}:null;
    return s;
  }catch{return initial();}
}
export function reduce(previous,event){
  const s=structuredClone(previous);
  const now=event.now??Date.now();
  if(!Number.isFinite(now))throw new Error('invalid_clock');
  const requireActive=()=>{if(s.status!=='active')throw new Error('not_active');};
  const requireWorking=()=>{requireActive();if(restRemaining(s,now)>0)throw new Error('rest_active');s.rest=null;};
  switch(event.type){
    case 'start': if(s.status==='idle')s.status='active';break;
    case 'draft':requireActive();s.draft=String(event.value);break;
    case 'record':{
      requireWorking();if(s.logs.length>=8)throw new Error('all_recorded');
      if(String(event.value).trim()===''||!Number.isFinite(Number(event.value))||Number(event.value)<0||Number(event.value)>600)throw new Error('invalid_value');
      s.logs.push({status:'completed',value:Number(event.value)});s.draft='';
      if(s.logs.length<8&&Number.isFinite(event.restSeconds)&&event.restSeconds>0){
        const totalMs=event.restSeconds*1000;s.rest={deadline:now+totalMs,totalMs,frozenMs:null};
      }
      break;
    }
    case 'skip':requireWorking();if(!event.reason)throw new Error('reason_required');if(s.logs.length>=8)throw new Error('all_recorded');s.logs.push({status:'skipped',value:null,reason:event.reason});s.draft='';break;
    case 'pause':{
      requireActive();const remaining=restRemaining(s,now);
      s.rest=remaining?{deadline:null,totalMs:s.rest.totalMs,frozenMs:remaining}:null;
      s.status='paused';break;
    }
    case 'resume':
      if(s.status==='paused'){
        if(s.rest)s.rest={deadline:now+s.rest.frozenMs,totalMs:s.rest.totalMs,frozenMs:null};
        s.status='active';
      }break;
    case 'extend-rest':
      requireActive();if(!restRemaining(s,now))throw new Error('rest_finished');
      s.rest.deadline+=30000;s.rest.totalMs+=30000;break;
    case 'end-rest':requireActive();s.rest=null;break;
    case 'rest-expired':if(s.status==='active'&&!restRemaining(s,now))s.rest=null;break;
    case 'finish':if(!['active','paused'].includes(s.status))throw new Error('not_active');s.status='finished';s.rest=null;s.completion=s.logs.length===8&&s.logs.every(l=>l.status==='completed')?'full':'partial';break;
    case 'video':
      if(s.homework==='queued'||s.homework==='ready')throw new Error('homework_locked');
      if(!Number.isInteger(event.index)||event.index<0||event.index>3||!['none','good','unclear','uploading','error'].includes(event.quality))throw new Error('invalid_video');
      s.videos[event.index]=event.quality;s.homework='draft';break;
    case 'submit':
      if(s.status!=='finished')throw new Error('not_finished');
      if(['queued','ready'].includes(s.homework))return s;
      if(s.videos.some(v=>['uploading','error'].includes(v)))throw new Error('uploads_pending');
      s.homework='queued';break;
    case 'review-error':if(s.homework==='queued')s.homework='error';break;
    case 'review-ready':if(s.homework==='queued')s.homework=s.videos.includes('unclear')?'needs_input':'ready';break;
    default:throw new Error('unknown_action');
  }
  return s;
}
export function example({quality='good',partial=false}={}){
  let s=reduce(initial(),{type:'start'});
  for(let i=0;i<(partial?5:8);i++)s=reduce(s,{type:'record',value:[30,28,20,18,20,16,25,22][i]});
  s=reduce(s,{type:'finish'});
  s=reduce(s,{type:'video',index:1,quality});
  s=reduce(s,{type:'video',index:2,quality:'good'});
  return s;
}
// A synthetic demonstration of the eligibility boundary, not an AI decision.
export function adaptation(s,stable=false){
  const supportedEvidence=[1,2].some(i=>s.videos[i]==='good'&&s.logs.slice(i*2,i*2+2).some(l=>l.status==='completed'));
  return s.homework==='ready'&&supportedEvidence?(stable?'progression':'focus'):'unchanged';
}
