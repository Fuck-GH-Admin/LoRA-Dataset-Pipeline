// Text/JSON Job collector using the original, approved MCP job identity.
// Does not execute commands, access the server directly, or retrieve images.
// Portable code: only the caller's status/read/pause/digest adapters do I/O.
const TERMINAL = new Set(["finished","failed","cancelled","timed_out","interrupted","expired"]);
const PENDING = new Set(["queued","running","approved","previewed"]);
const B64 = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/";
const fail = (condition, message) => { if (!condition) throw new Error(message); };

export function decodeBase64(s) {
  fail(typeof s === "string" && /^(?:[A-Za-z0-9+/]{4})*(?:[A-Za-z0-9+/]{2}==|[A-Za-z0-9+/]{3}=)?$/.test(s), "invalid base64");
  const bytes = new Uint8Array(s.length/4*3 - (s.endsWith("==")?2:s.endsWith("=")?1:0));
  let at=0;
  for(let i=0;i<s.length;i+=4) {
    const v=(B64.indexOf(s[i])<<18)|(B64.indexOf(s[i+1])<<12)|
      ((s[i+2]==="="?0:B64.indexOf(s[i+2]))<<6)|(s[i+3]==="="?0:B64.indexOf(s[i+3]));
    if(at<bytes.length) bytes[at++]=(v>>16)&255;
    if(at<bytes.length) bytes[at++]=(v>>8)&255;
    if(at<bytes.length) bytes[at++]=v&255;
  }
  return bytes;
}
export function decodeUtf8(bytes) {
  return decodeURIComponent(Array.from(bytes,b=>"%"+b.toString(16).padStart(2,"0")).join(""));
}

export function unwrapTool(reply) {
  fail(reply && !reply.isError && !reply.error, "tool returned an error; inspect the original response");
  let data=reply.structuredContent ?? reply.result ?? reply;
  if(data && !data.id && !data.job_id) {
    const raw=data.text ?? data.content?.find(x=>x.type==="text")?.text;
    if(typeof raw==="string") data=JSON.parse(raw);
  }
  fail(data && typeof data==="object", "invalid tool response");
  return data;
}

export async function collectJob(jobId, adapter, options={}) {
  const {maxPolls=5,maxRetries=1,maxBytes=1024*1024,chunkBytes=16384,maxReads=64,
         expectedDigest=null,cursor=null}=options;
  fail(typeof jobId==="string" && /^[0-9a-f]{32}$/.test(jobId),"invalid job id");
  for(const [name,n,min,max] of [
    ["maxPolls",maxPolls,1,100],["maxRetries",maxRetries,0,5],["maxBytes",maxBytes,0,8*1024*1024],
    ["chunkBytes",chunkBytes,1,65536],["maxReads",maxReads,1,4096]
  ]) fail(Number.isInteger(n)&&n>=min&&n<=max,"invalid "+name);
  fail(typeof adapter.status==="function"&&typeof adapter.read==="function"&&
       typeof adapter.pause==="function","status/read/pause adapters required");
  if(expectedDigest!==null) fail(/^[0-9a-f]{64}$/.test(expectedDigest),"invalid approved digest");
  const calls={status:0,read:0,transportRetries:0};
  async function invoke(kind, op) {
    for(let attempt=0;;attempt++){
      calls[kind]++;
      try { return await op(); }
      catch(e) {
        // Only explicitly classified transient *transport* failures are retried.
        // Policy/permission denials, output validation errors and business failures are not.
        if(attempt>=maxRetries || adapter.retryable?.(e)!==true) throw e;
        calls.transportRetries++;
        await adapter.pause(Math.min(8,2**attempt));
      }
    }
  }
  let state;
  for(let i=0;i<maxPolls;i++){
    state=await invoke("status",()=>adapter.status({job_id:jobId}));
    fail(state.id===jobId,"wrong status identity");
    if(expectedDigest!==null) fail(state.digest===expectedDigest,"approved plan digest mismatch");
    if(TERMINAL.has(state.state)) break;
    fail(PENDING.has(state.state),"unknown job state");
    if(i+1<maxPolls) await adapter.pause(Math.min(8,1+i));
  }
  if(!TERMINAL.has(state.state)){
    fail(cursor===null,"finished job cursor cannot become pending");
    return {status:"pending",job_id:jobId,job:state,cursor:null,calls};
  }
  fail(Number.isInteger(state.exit_code)||state.exit_code===null,"invalid exit code");
  const totals={stdout:state.stdout_bytes,stderr:state.stderr_bytes};
  for(const name of ["stdout","stderr"]){
    fail(Number.isInteger(totals[name])&&totals[name]>=0,"invalid stream length");
    fail(state[name+"_dropped"]===0,"dropped output");
    fail(state[name+"_available"]===totals[name],"output unavailable or truncated");
  }
  fail(totals.stdout+totals.stderr<=maxBytes,"oversized output; request a bounded text result");
  const saved={version:1,job_id:jobId,digest:state.digest??null,state:state.state,totals,
               streams:{stdout:[],stderr:[]}};
  if(cursor!==null){
    fail(cursor.version===1&&cursor.job_id===jobId&&cursor.digest===saved.digest&&
         cursor.state===saved.state&&cursor.totals?.stdout===totals.stdout&&cursor.totals?.stderr===totals.stderr,
         "cursor belongs to another job or output");
    fail(Array.isArray(cursor.streams?.stdout)&&Array.isArray(cursor.streams?.stderr),"invalid cursor");
    saved.streams={stdout:[...cursor.streams.stdout],stderr:[...cursor.streams.stderr]};
  }
  async function validateChunk(c,name,offset,limit=null){
    fail(c.job_id===jobId&&c.stream===name&&c.state===state.state,"wrong chunk identity/state");
    fail(c.offset===offset&&c.available_bytes===totals[name]&&c.dropped_bytes===0&&c.encoding==="base64",
         "wrong offset, lost bytes, or encoding");
    const bytes=decodeBase64(c.data);
    fail((limit===null||bytes.length<=limit)&&c.next_offset===offset+bytes.length&&c.next_offset<=totals[name],
         "bad byte range");
    fail(/^[0-9a-f]{64}$/.test(c.sha256),"missing chunk digest");
    if(adapter.digest) fail(await adapter.digest(bytes)===c.sha256,"chunk digest mismatch");
    fail(c.eof===(c.next_offset===totals[name]),"premature/missing EOF");
    fail(c.eof||bytes.length>0,"zero progress");
    return bytes;
  }
  let budget=maxReads;
  const decoded={};
  for(const name of ["stdout","stderr"]){
    let offset=0,eof=false;
    const chunks=saved.streams[name];
    fail(chunks.length<=4096,"cursor has too many chunks");
    const bytes=new Uint8Array(totals[name]);
    for(const c of chunks){
      fail(!eof,"cursor has data after EOF");
      const part=await validateChunk(c,name,offset);
      bytes.set(part,offset);offset=c.next_offset;eof=c.eof;
    }
    while(!eof){
      if(budget===0) return {status:"needs_more_output",job_id:jobId,job:state,cursor:saved,calls};
      budget--;
      let c;
      try {
        c=await invoke("read",()=>adapter.read({job_id:jobId,stream:name,offset,limit:chunkBytes,encoding:"base64"}));
      } catch(e) {
        // Preserve already checked chunks; caller decides whether a further read is allowed.
        // No silent retry of an error returned by an MCP safety/permission check.
        return {status:"read_error",job_id:jobId,job:state,cursor:saved,calls,
                error_type:e?.name??"Error",error:String(e?.message??e).slice(0,500)};
      }
      const part=await validateChunk(c,name,offset,chunkBytes);
      bytes.set(part,offset);offset=c.next_offset;eof=c.eof;
      chunks.push(c);
    }
    decoded[name]=decodeUtf8(bytes); // Never decode split UTF-8 fragments separately.
  }
  return {status:"collected",job_id:jobId,job:state,
          ok:state.state==="finished"&&state.exit_code===0,stdout:decoded.stdout,stderr:decoded.stderr,
          calls,chunk_digests_verified:typeof adapter.digest==="function"};
}
