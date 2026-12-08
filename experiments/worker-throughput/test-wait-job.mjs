import {test} from "node:test";
import assert from "node:assert/strict";
import {createHash} from "node:crypto";
import {readFileSync} from "node:fs";
import {collectJob,decodeUtf8} from "./wait-job.mjs";

const id="a".repeat(32);
const digest=b=>createHash("sha256").update(b).digest("hex");
function fixture({states=["queued","running","finished"],stdout="中文\ntest\n",stderr="diagnostic\n",exit=0}={}){
  const streams={stdout:Buffer.from(stdout),stderr:Buffer.from(stderr)};
  const calls=[];
  let count=0;
  const adapter={
    pause:async()=>{},
    digest,
    status:async({job_id})=>{
      assert.equal(job_id,id);
      const state=states[Math.min(count++,states.length-1)];
      calls.push(["status",state]);
      return {id,state,exit_code:state==="finished"||state==="failed"?exit:null,
        stdout_bytes:streams.stdout.length,stderr_bytes:streams.stderr.length,
        stdout_available:streams.stdout.length,stderr_available:streams.stderr.length,
        stdout_dropped:0,stderr_dropped:0};
    },
    read:async({job_id,stream,offset,limit,encoding})=>{
      assert.equal(job_id,id);assert.equal(encoding,"base64");
      calls.push(["read",stream,offset]);
      const all=streams[stream], chunk=all.subarray(offset,offset+limit);
      return {job_id:id,state:states.at(-1),stream,offset,next_offset:offset+chunk.length,
              available_bytes:all.length,dropped_bytes:0,encoding,data:chunk.toString("base64"),
              sha256:digest(chunk),eof:offset+chunk.length===all.length};
    }
  };
  return {adapter,calls,streams};
}
test("queued/running to terminal; split UTF-8 and both streams",async()=>{
  const {adapter,calls,streams}=fixture();
  const out=await collectJob(id,adapter,{chunkBytes:2});
  assert.equal(out.status,"collected");assert.equal(out.ok,true);
  assert.equal(out.calls.status,3);assert.equal(out.chunk_digests_verified,true);
  assert.equal(decodeUtf8(out.stdout),streams.stdout.toString());
  assert.equal(decodeUtf8(out.stderr),streams.stderr.toString());
  assert.equal(calls[2][1],"finished");
  assert.equal(calls[3][0],"read");
});
test("real captured Bash-MCP envelopes, seven offset reads",async()=>{
  const t=JSON.parse(readFileSync(new URL("./tunnel-transcript.json",import.meta.url)));
  let i=0;
  const out=await collectJob(t.job.id,{pause:async()=>{},digest,status:async()=>t.job,
    read:async({job_id,stream,offset,limit,encoding})=>{
      const chunk=t.chunks[i++];
      assert.equal(chunk.job_id,job_id);assert.equal(chunk.stream,stream);
      assert.equal(chunk.offset,offset);assert.equal(limit,7);assert.equal(encoding,"base64");
      return chunk;
    }},{chunkBytes:7});
  assert.equal(i,7);
  assert.equal(decodeUtf8(out.stdout),"worker-fixture\n中文分段\n");
  assert.equal(decodeUtf8(out.stderr),"fixture stderr\n");
  assert.equal(out.ok,true);
});
test("nonzero exit preserves stdout and stderr; not success",async()=>{
  const {adapter}=fixture({states:["failed"],stdout:"partial",stderr:"failure",exit:2});
  const out=await collectJob(id,adapter);
  assert.equal(out.ok,false);assert.equal(out.job.exit_code,2);
  assert.equal(decodeUtf8(out.stdout),"partial");assert.equal(decodeUtf8(out.stderr),"failure");
});
test("read/status response loss retried using original id and offset",async()=>{
  const {adapter,calls}=fixture({states:["finished"]});
  const oldStatus=adapter.status,oldRead=adapter.read;
  let sf=true,rf=true;
  adapter.status=async a=>{if(sf){sf=false;throw new Error("lost status");}return oldStatus(a);};
  adapter.read=async a=>{if(rf){rf=false;assert.equal(a.offset,0);throw new Error("lost read");}return oldRead(a);};
  const out=await collectJob(id,adapter,{chunkBytes:3});
  assert.equal(out.ok,true);assert.equal(out.calls.transportRetries,2);
  assert.deepEqual(calls[1],["read","stdout",0]);
});
test("pending poll budget returns original id, never terminal success",async()=>{
  const {adapter,calls}=fixture({states:["running"]});
  const out=await collectJob(id,adapter,{maxPolls:2});
  assert.equal(out.status,"pending");assert.equal(out.job_id,id);
  assert.equal(out.calls.status,2);assert.equal(out.calls.read,0);
  assert.equal(calls.length,2);
});
test("reject dropped or inaccessible output and excessive payload",async()=>{
  for (const field of ["stdout_dropped","stdout_available"]){
    const {adapter}=fixture({states:["finished"]});
    const fn=adapter.status;adapter.status=async a=>({...await fn(a),[field]:1});
    await assert.rejects(collectJob(id,adapter),/dropped|unavailable/);
  }
  const {adapter}=fixture({states:["finished"]});
  await assert.rejects(collectJob(id,adapter,{maxBytes:1}),/oversized/);
});
test("reject wrong job, offset, EOF or digest",async()=>{
  for(const change of [{job_id:"b".repeat(32)},{offset:1},{eof:true},{sha256:"0".repeat(64)}]){
    const {adapter}=fixture({states:["finished"]});
    const fn=adapter.read;adapter.read=async a=>({...await fn(a),...change});
    await assert.rejects(collectJob(id,adapter,{chunkBytes:2}),/identity|offset|EOF|digest/);
  }
});
test("zero-length streams and cancellation are not confused with queued",async()=>{
  const {adapter}=fixture({states:["cancelled"],stdout:"",stderr:"",exit:0});
  const out=await collectJob(id,adapter);
  assert.equal(out.status,"collected");assert.equal(out.ok,false);
  assert.equal(out.stdout.length,0);assert.equal(out.stderr.length,0);
  assert.equal(out.calls.read,2);
});
