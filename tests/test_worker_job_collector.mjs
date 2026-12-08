import {test} from "node:test";
import assert from "node:assert/strict";
import {createHash} from "node:crypto";
import {readFileSync} from "node:fs";
import {collectJob,unwrapTool} from "../scripts/worker_job_collector.mjs";

const id="a".repeat(32), approved="b".repeat(64);
const digest=b=>createHash("sha256").update(b).digest("hex");
function fixture({states=["queued","running","finished"],stdout="中文\ntest\n",stderr="diagnostic\n",exit=0}={}){
  const streams={stdout:Buffer.from(stdout),stderr:Buffer.from(stderr)};
  const calls=[];
  let count=0;
  const adapter={
    pause:async()=>{},digest,
    status:async({job_id})=>{
      assert.equal(job_id,id);
      const state=states[Math.min(count++,states.length-1)];
      calls.push(["status",state]);
      return {id,digest:approved,state,exit_code:state==="finished"||state==="failed"?exit:null,
        stdout_bytes:streams.stdout.length,stderr_bytes:streams.stderr.length,
        stdout_available:streams.stdout.length,stderr_available:streams.stderr.length,
        stdout_dropped:0,stderr_dropped:0};
    },
    read:async({job_id,stream,offset,limit,encoding})=>{
      assert.equal(job_id,id);assert.equal(encoding,"base64");
      calls.push(["read",stream,offset]);
      const all=streams[stream],chunk=all.subarray(offset,offset+limit);
      return {job_id:id,state:states.at(-1),stream,offset,next_offset:offset+chunk.length,
        available_bytes:all.length,dropped_bytes:0,encoding,data:chunk.toString("base64"),
        sha256:digest(chunk),eof:offset+chunk.length===all.length};
    }
  };
  return {adapter,calls,streams};
}
test("queued/running then terminal, split Unicode, complete both streams",async()=>{
  const {adapter,streams}=fixture();
  const out=await collectJob(id,adapter,{chunkBytes:2,expectedDigest:approved});
  assert.equal(out.ok,true);assert.equal(out.status,"collected");
  assert.equal(out.calls.status,3);assert.equal(out.stdout,streams.stdout.toString());
  assert.equal(out.stderr,streams.stderr.toString());
  assert.equal(out.chunk_digests_verified,true);
});
test("pending poll returns original id; next call continues without executing a job",async()=>{
  const {adapter,calls}=fixture();
  const p=await collectJob(id,adapter,{maxPolls:1});
  assert.equal(p.status,"pending");assert.equal(p.job_id,id);assert.equal(p.calls.read,0);
  const out=await collectJob(id,adapter);
  assert.equal(out.ok,true);
  assert.deepEqual(calls.slice(0,3),[["status","queued"],["status","running"],["status","finished"]]);
});
test("bounded output cursor resumes exact byte offsets including split UTF-8",async()=>{
  const {adapter,calls,streams}=fixture({states:["finished"]});
  let out=await collectJob(id,adapter,{maxReads:2,chunkBytes:2});
  assert.equal(out.status,"needs_more_output");
  assert.equal(out.cursor.streams.stdout.at(-1).next_offset,4);
  const cursor=JSON.parse(JSON.stringify(out.cursor));
  out=await collectJob(id,adapter,{cursor,chunkBytes:2});
  assert.equal(out.stdout,streams.stdout.toString());assert.equal(out.stderr,streams.stderr.toString());
  assert.equal(calls.filter(x=>x[0]==="read"&&x[1]==="stdout"&&x[2]===0).length,1);
  assert.equal(calls.filter(x=>x[0]==="read"&&x[1]==="stdout"&&x[2]===4).length,1);
  await assert.rejects(collectJob(id,adapter,{cursor:{...cursor,job_id:"c".repeat(32)}}),/cursor belongs/);
});
test("same-id/offset transient retry, explicit transport classification only",async()=>{
  const {adapter}=fixture({states:["finished"]});
  const status=adapter.status,read=adapter.read;
  let sf=true,rf=true;
  adapter.retryable=e=>e.transient===true;
  adapter.status=async a=>{if(sf){sf=false;throw Object.assign(new Error("502"),{transient:true});}return status(a);};
  adapter.read=async a=>{if(rf){rf=false;assert.equal(a.offset,0);throw Object.assign(new Error("503"),{transient:true});}return read(a);};
  const out=await collectJob(id,adapter,{chunkBytes:3});
  assert.equal(out.ok,true);assert.equal(out.calls.transportRetries,2);
});
test("permission/other tool failure does not retry or bypass; checked cursor retained",async()=>{
  const {adapter}=fixture({states:["finished"]});
  const read=adapter.read;
  adapter.read=async a=>{if(a.offset===3)throw new Error("permission denied");return read(a);};
  const out=await collectJob(id,adapter,{chunkBytes:3});
  assert.equal(out.status,"read_error");assert.equal(out.calls.transportRetries,0);
  assert.equal(out.calls.read,2);assert.equal(out.cursor.streams.stdout.at(-1).next_offset,3);
});
test("actual captured tunnel transcript, seven offset reads",async()=>{
  const t=JSON.parse(readFileSync(new URL("../experiments/worker-throughput/tunnel-transcript.json",import.meta.url)));
  let i=0;
  const out=await collectJob(t.job.id,{pause:async()=>{},digest,status:async()=>t.job,
    read:async({job_id,stream,offset,limit,encoding})=>{
      const chunk=t.chunks[i++];
      assert.equal(chunk.job_id,job_id);assert.equal(chunk.stream,stream);
      assert.equal(chunk.offset,offset);assert.equal(limit,7);assert.equal(encoding,"base64");
      return chunk;
    }},{chunkBytes:7});
  assert.equal(i,7);assert.equal(out.stdout,"worker-fixture\n中文分段\n");assert.equal(out.stderr,"fixture stderr\n");
});
test("failed job retains output; cannot become business success",async()=>{
  const {adapter}=fixture({states:["failed"],stdout:"partial",stderr:"failure",exit:2});
  const out=await collectJob(id,adapter);
  assert.equal(out.ok,false);assert.equal(out.job.exit_code,2);
  assert.equal(out.stdout,"partial");assert.equal(out.stderr,"failure");
});
test("wrong digest, offset, EOF, dropped, inaccessible or oversized data rejected",async()=>{
  const {adapter}=fixture({states:["finished"]});
  await assert.rejects(collectJob(id,adapter,{expectedDigest:"f".repeat(64)}),/digest mismatch/);
  await assert.rejects(collectJob(id,adapter,{maxBytes:1}),/oversized/);
  for(const change of [{job_id:"c".repeat(32)},{offset:1},{eof:true},{sha256:"0".repeat(64)},{dropped_bytes:1}]){
    const {adapter}=fixture({states:["finished"]});
    const read=adapter.read;adapter.read=async a=>({...await read(a),...change});
    await assert.rejects(collectJob(id,adapter,{chunkBytes:2}),/identity|offset|EOF|digest/);
  }
  for(const field of ["stdout_dropped","stdout_available"]){
    const {adapter}=fixture({states:["finished"]});
    const status=adapter.status;adapter.status=async a=>({...await status(a),[field]:1});
    await assert.rejects(collectJob(id,adapter),/dropped|unavailable/);
  }
});
test("empty streams and cancel; requires actual EOF receipts",async()=>{
  const {adapter}=fixture({states:["cancelled"],stdout:"",stderr:""});
  const out=await collectJob(id,adapter);
  assert.equal(out.ok,false);assert.equal(out.stdout,"");assert.equal(out.stderr,"");assert.equal(out.calls.read,2);
});
test("normal tool envelopes, explicit denial not retried by default",()=>{
  assert.equal(unwrapTool({text:'{"id":"x"}'}).id,"x");
  assert.equal(unwrapTool({structuredContent:{id:"x"}}).id,"x");
  assert.equal(unwrapTool({result:{content:[{type:"text",text:'{"job_id":"x"}'}]}}).job_id,"x");
  assert.throws(()=>unwrapTool({isError:true,content:[{type:"text",text:"denied"}]}),/error/);
});
