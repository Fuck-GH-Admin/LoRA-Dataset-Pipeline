import assert from 'node:assert/strict';
import {test} from 'node:test';
import {makeWorker} from '../scripts/worker_page_client.mjs';
const session="test-worker";
const ticket={round_id:"round-test",session,task_id:"task-1",epoch:1,work_id:1,page:0,image_sha256:"a".repeat(64)};
const planId="b".repeat(32), digest="c".repeat(64);
const cwd="/srv/lora-dataset-pipeline/source";
function harness({badPlan=false,approval=false,missingImage=false,mismatch=false,failed=false,split=false,pending=false}={}){
  const calls=[],emits=[],pics=[];let command="",poll=0;
  const response=()=>command.includes(" fetch ")?{status:"page",ticket,metadata:{Title:"中文测试"},raw:{predictions:{a:"b"}}}:
    {status:"saved",saved:true,next_page:{status:"page",ticket:{...ticket,page:1},metadata:{Title:"后续"}}};
  const encoded=()=>Buffer.from(JSON.stringify(response()));
  const call=async(n,a)=>{
    calls.push([n,a]);
    if(n==="preview_command"){command=a.command;poll=0;return {text:JSON.stringify({ok:true,executed:false,operator_approval_required:approval,
      plan_id:planId,sha256:digest,plan:{id:planId,command:badPlan?"false":command,cwd,timeout_seconds:a.timeout_seconds,input:null,effective_uid:0}})}}
    if(n==="execute_plan")return {text:JSON.stringify({job_id:planId})};
    if(n==="job_status")return {text:JSON.stringify({id:planId,digest,state:pending?"queued":poll++?"finished":"queued",exit_code:failed?1:0,
      stdout_bytes:encoded().length,stderr_bytes:0,stdout_dropped:0,stderr_dropped:0})};
    if(n==="read_output"){const b=encoded(),end=split?Math.min(a.offset+7,b.length):b.length;return {text:JSON.stringify({
      job_id:planId,offset:mismatch?a.offset+1:a.offset,next_offset:end,available_bytes:b.length,dropped_bytes:0,
      data:b.subarray(a.offset,end).toString("base64"),eof:end===b.length})}}
    if(n==="image_output")return {content:"Tool returned multimodal content.",content_items:missingImage?[]:[{type:"image",mimeType:"image/png",data:"AA=="}]};
    throw Error(n);
  };
  return {w:makeWorker({call,emit:x=>emits.push(x),picture:x=>pics.push(x),session,pause:async()=>{}}),calls,emits,pics};
}
test("fetch forwards actual native content_items, complete UTF8, same jobs",async()=>{
  const h=harness({split:true});const r=await h.w.fetch();
  assert.equal(r.status,"view_delivered");assert.equal(h.emits[0].metadata.Title,"中文测试");
  assert.equal(h.pics.length,1);assert.equal(h.calls.filter(x=>x[0]==="preview_command").length,2);
});
test("next-page ticket skips separate JSON fetch",async()=>{
  const h=harness();await h.w.fetch(ticket);assert.equal(h.calls.filter(x=>x[0]==="preview_command").length,1);
});
test("report quotes JSON, passes actual next-page receipt",async()=>{
  const h=harness();const r=await h.w.report(ticket,{refined:{caption:"it's blue"},normalized_tags:[],search_tags_zh:[]},[planId]);
  assert.equal(r.next_page.ticket.page,1);
  assert.match(h.calls[0][1].command,/printf '%s'/);
  assert.ok(h.calls[0][1].command.includes("it'\\''s blue"));
});
test("reject changed preview and manual approval",async()=>{
  for(const opt of [{badPlan:true},{approval:true}]){const h=harness(opt);await assert.rejects(h.w.fetch());assert.equal(h.calls.length,1)}
});
test("missing native image must never produce observed result",async()=>{
  const h=harness({missingImage:true});await assert.rejects(h.w.fetch(ticket),/no unique native image/);
  assert.equal(h.pics.length,0);
});
test("reject split output cursor mismatch",async()=>{
  const h=harness({mismatch:true});await assert.rejects(h.w.fetch(),/cursor mismatch/);
  assert.equal(h.calls.filter(x=>x[0]==="preview_command").length,1);
});
test("do not reexecute a failed job",async()=>{
  const h=harness({failed:true});await assert.rejects(h.w.fetch(),/Job/);
  assert.equal(h.calls.filter(x=>x[0]==="execute_plan").length,1);
});
test("reject unscoped tickets before any command",async()=>{
  const h=harness();await assert.rejects(h.w.fetch({...ticket,session:"other"}));
  assert.equal(h.calls.length,0);
});

test("bounded polling preserves the original pending job",async()=>{
  const h=harness({pending:true});await assert.rejects(h.w.fetch(),new RegExp("Job still pending: "+planId));
  assert.equal(h.calls.filter(x=>x[0]==="execute_plan").length,1);
  assert.equal(h.calls.filter(x=>x[0]==="job_status").length,6);
});
