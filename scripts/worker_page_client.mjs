// Dependency-free facade for an authorized Chat tool-orchestration environment.
// A fresh runtime may inline this source; no persistent tool or MCP is required.
export function makeWorker({call, emit, picture, session, cwd="/srv/lora-dataset-pipeline/source",
                            pause=ms=>new Promise(r=>setTimeout(r,ms))}) {
  const id=s=>typeof s==="string" && /^[A-Za-z0-9][A-Za-z0-9_.-]{0,159}$/.test(s);
  const hex=s=>typeof s==="string" && /^[a-f0-9]{64}$/.test(s);
  const job=s=>typeof s==="string" && /^[a-f0-9]{32}$/.test(s);
  const check=(ok,msg)=>{if(!ok)throw Error(msg)};
  check(id(session),"invalid session");
  const py="/opt/ppt-slide-extract/venv/bin/python3";
  const api=py+" scripts/worker_page_cli.py ";
  const t=x=>{
    check(x && x.session===session && id(x.round_id) && id(x.task_id) && hex(x.image_sha256) &&
      Number.isSafeInteger(x.epoch)&&x.epoch>0&&Number.isSafeInteger(x.work_id)&&x.work_id>0&&
      Number.isSafeInteger(x.page)&&x.page>=0,"invalid page ticket");
    return x;
  };
  const view=(x,crop)=>py+" scripts/worker_cache_chat.py view --round "+x.round_id+
    " --task "+x.task_id+" --session "+session+" --epoch "+x.epoch+" --work "+x.work_id+
    " --page "+x.page+(crop?" --crop "+crop.join(" "):"")+" --temporary-output";
  const quote=s=>"'"+s.replace(/'/g,"'\\''")+"'";
  const unpack=r=>{
    check(r&&!r.isError,"tool error");
    return r.structuredContent??(typeof r.text==="string"?JSON.parse(r.text):
      Array.isArray(r.content)?JSON.parse(r.content[0].text):r);
  };
  const op=async(n,a)=>unpack(await call(n,a));
  const bytes=s=>{
    const a="ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/";
    check(typeof s==="string" && /^[A-Za-z0-9+/]*={0,2}$/.test(s)&&s.length%4===0,"invalid base64");
    let b=0,k=0,out=[];
    for(const c of s){if(c==="=")break;b=(b<<6)|a.indexOf(c);k+=6;if(k>=8){k-=8;out.push((b>>k)&255)}}
    return out;
  };
  async function read(s,stream="stdout"){
    const size=s[stream+"_bytes"], drop=s[stream+"_dropped"];
    check(Number.isSafeInteger(size)&&size>=0&&size<=4*1024*1024&&drop===0,"invalid/truncated output");
    let offset=0,parts=[];
    for(let n=0;n<512;n++){
      const r=await op("read_output",{job_id:s.id,stream,offset,limit:65536,encoding:"base64"});
      const b=bytes(r.data);
      check(r.job_id===s.id&&r.offset===offset&&r.available_bytes===size&&r.dropped_bytes===0&&
        r.next_offset===offset+b.length&&r.next_offset<=size,"output cursor mismatch");
      parts.push(b.map(v=>"%"+v.toString(16).padStart(2,"0")).join(""));
      if(r.eof){check(r.next_offset===size,"incomplete output");return decodeURIComponent(parts.join(""))}
      check(b.length>0,"output stalled");offset=r.next_offset;
    }
    throw Error("output bound exceeded");
  }
  async function run(command,timeout=90){
    const p=await op("preview_command",{command,cwd,timeout_seconds:timeout});
    const v=p.plan;
    check(p.ok===true&&p.executed===false&&p.operator_approval_required===false&&
      job(p.plan_id)&&hex(p.sha256)&&v?.id===p.plan_id&&v.command===command&&v.cwd===cwd&&
      v.input===null&&v.timeout_seconds===timeout&&v.effective_uid===0,
      "preview requires explicit review/approval or differs from the authorized command");
    let e;
    try { e=await op("execute_plan",{plan_id:p.plan_id,sha256:p.sha256,confirm:true,
      review:"Exact authorized Worker page command, cwd, timeout, stdin and approval mode checked."}); }
    catch(err){throw Error("Execution response uncertain for plan "+p.plan_id+"; inspect the original job: "+String(err))}
    check(e.job_id===p.plan_id,"job identity mismatch");
    for(let i=0;i<80;i++){
      let s;try{s=await op("job_status",{job_id:e.job_id})}catch(err){throw Error("Status unavailable for job "+e.job_id+"; continue original job: "+String(err))}
      check(s.id===e.job_id&&s.digest===p.sha256,"job digest mismatch");
      if(!["queued","running"].includes(s.state)){
        if(s.state==="finished"&&s.exit_code===0)return s;
        // Do not re-execute failed or uncertain jobs. Preserve original identity and diagnostics.
        let detail="";try{detail=await read(s)}catch{}
        if(!detail)try{detail=await read(s,"stderr")}catch{}
        throw Error("Job "+s.id+" "+s.state+" / "+s.exit_code+": "+detail.slice(0,2000));
      }
      await pause(500);
    }
    throw Error("Job still pending: "+e.job_id+"; resume the same job, do not submit another");
  }
  async function json(command){const s=await run(command);try{return JSON.parse(await read(s))}catch(err){throw Error("Read original job "+s.id+"; do not reexecute: "+String(err))}}
  async function fetch(ticket,crop){
    const packet=ticket?{status:"page",ticket:t(ticket)}:
      await json(api+"fetch --session "+session);
    emit(packet);
    if(packet.status!=="page")return packet;
    const x=t(packet.ticket);
    if(crop)check(Array.isArray(crop)&&crop.length===4&&crop.every(n=>Number.isSafeInteger(n)&&n>=0)&&
      crop[0]<crop[2]&&crop[1]<crop[3],"invalid crop");
    const command=view(x,crop);
    if(!crop&&packet.view_command)check(packet.view_command===command,"server view command mismatch");
    const s=await run(command);
    // A successful render is not evidence that the model saw the image.
    emit({ticket:x,view_job:s.id});
    const r=await call("image_output",{job_id:s.id});
    check(!r?.isError,"native image delivery refused");
    const items=r?.content_items??(Array.isArray(r?.content)?r.content:[]);
    const images=items.filter(b=>b.type==="image");
    check(images.length===1,"no unique native image returned; do not annotate");
    picture(images[0]);
    return {status:"view_delivered",ticket:x,view_job:s.id};
  }
  async function report(ticket,annotation,viewJobs,disposition,reason){
    const x=t(ticket);
    check(Array.isArray(viewJobs)&&viewJobs.length<=128&&viewJobs.every(job),"invalid view jobs");
    const payload=disposition?{ticket:x,disposition,reason,view_jobs:viewJobs}:
      {ticket:x,annotation,view_jobs:viewJobs};
    const r=await json("printf '%s' "+quote(JSON.stringify(payload))+" | "+api+"report --session "+session);
    emit(r);return r;
  }
  return {fetch,report};
}
