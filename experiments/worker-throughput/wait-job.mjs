// Test-only transport adapter. No command execution or automatic resubmission.
// A caller provides real job_status/read_output functions and a bounded pause.
const terminal = new Set(["finished","failed","cancelled","timed_out","interrupted","expired"]);
const pending = new Set(["queued","running","approved","previewed"]);
const B64 = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/";
function requireThat(ok, message) { if (!ok) throw new Error(message); }

export function decodeBase64(s) {
  requireThat(typeof s === "string" && /^(?:[A-Za-z0-9+/]{4})*(?:[A-Za-z0-9+/]{2}==|[A-Za-z0-9+/]{3}=)?$/.test(s), "invalid base64");
  const n = s.length/4*3 - (s.endsWith("==")?2:s.endsWith("=")?1:0);
  const bytes = new Uint8Array(n);
  let at=0;
  for (let i=0;i<s.length;i+=4) {
    const a=B64.indexOf(s[i]), b=B64.indexOf(s[i+1]);
    const c=s[i+2]==="="?0:B64.indexOf(s[i+2]), d=s[i+3]==="="?0:B64.indexOf(s[i+3]);
    const v=(a<<18)|(b<<12)|(c<<6)|d;
    if (at<n) bytes[at++]=(v>>16)&255;
    if (at<n) bytes[at++]=(v>>8)&255;
    if (at<n) bytes[at++]=v&255;
  }
  return bytes;
}
export function decodeUtf8(bytes) {
  // Decode the assembled byte sequence, never individual possibly split UTF-8 chunks.
  return decodeURIComponent(Array.from(bytes,b=>"%"+b.toString(16).padStart(2,"0")).join(""));
}
export async function collectJob(jobId, adapter, options={}) {
  const {maxPolls=30,maxRetries=2,maxBytes=1024*1024,chunkBytes=16384,maxReads=4096}=options;
  requireThat(typeof jobId==="string" && /^[0-9a-f]{32}$/.test(jobId),"invalid job id");
  requireThat(Number.isInteger(maxPolls)&&maxPolls>0&&Number.isInteger(maxRetries)&&maxRetries>=0 &&
              Number.isInteger(maxBytes)&&maxBytes>=0&&Number.isInteger(chunkBytes)&&chunkBytes>0 &&
              Number.isInteger(maxReads)&&maxReads>0,"invalid bounds");
  requireThat(typeof adapter.status==="function"&&typeof adapter.read==="function"&&
              typeof adapter.pause==="function","status, read, pause required");
  const calls={status:0,read:0,transportRetries:0};
  // Retry only transport read/status calls, always with the same identifier and offset.
  async function retry(kind, op) {
    for(let attempt=0;;attempt++){
      calls[kind]++;
      try{return await op();}
      catch(e){
        if(attempt>=maxRetries)throw e;
        calls.transportRetries++;
        await adapter.pause(Math.min(8,2**attempt));
      }
    }
  }
  let state;
  for(let i=0;i<maxPolls;i++){
    state=await retry("status",()=>adapter.status({job_id:jobId}));
    requireThat(state.id===jobId,"wrong status identity");
    if(terminal.has(state.state))break;
    requireThat(pending.has(state.state),"unknown job state");
    if(i+1<maxPolls)await adapter.pause(Math.min(8,1+i));
  }
  if(!terminal.has(state.state)){
    // Not completion; caller must retain original ID and resume polling.
    return {status:"pending",job_id:jobId,job:state,calls};
  }
  requireThat(Number.isInteger(state.exit_code)||state.exit_code===null,"invalid exit code");
  requireThat(Number.isInteger(state.stdout_bytes)&&Number.isInteger(state.stderr_bytes)&&
              state.stdout_bytes>=0&&state.stderr_bytes>=0&&state.stdout_bytes+state.stderr_bytes<=maxBytes,
              "invalid or oversized output; resume with an explicit bound");
  async function stream(name){
    const total=state[name+"_bytes"];
    requireThat(state[name+"_dropped"]===0,"dropped output");
    requireThat(state[name+"_available"]===total,"output unavailable or truncated");
    const result=new Uint8Array(total);
    let offset=0;
    for(let i=0;i<maxReads;i++){
      const c=await retry("read",()=>adapter.read({job_id:jobId,stream:name,offset,
                                                   limit:chunkBytes,encoding:"base64"}));
      requireThat(c.job_id===jobId&&c.stream===name&&c.state===state.state,"wrong chunk identity/state");
      requireThat(c.offset===offset&&c.available_bytes===total&&c.dropped_bytes===0&&c.encoding==="base64",
                  "wrong offset, lost bytes, or encoding");
      const bytes=decodeBase64(c.data);
      requireThat(bytes.length<=chunkBytes&&c.next_offset===offset+bytes.length&&c.next_offset<=total,"bad byte range");
      requireThat(/^[0-9a-f]{64}$/.test(c.sha256),"missing chunk digest");
      if(adapter.digest)requireThat(await adapter.digest(bytes)===c.sha256,"chunk digest mismatch");
      result.set(bytes,offset);
      offset=c.next_offset;
      requireThat(c.eof===(offset===total),"premature/missing EOF");
      if(c.eof)return result;
      requireThat(bytes.length>0,"zero progress");
    }
    throw new Error("read budget exhausted; retain job id and offset");
  }
  const stdout=await stream("stdout"),stderr=await stream("stderr");
  return {status:"collected",job_id:jobId,job:state,ok:state.state==="finished"&&state.exit_code===0,
          stdout,stderr,calls,chunk_digests_verified:typeof adapter.digest==="function"};
}
