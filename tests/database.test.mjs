import { test, before, after } from 'node:test';
import assert from 'node:assert/strict';
import { readFile } from 'node:fs/promises';
import { PGlite } from '@electric-sql/pglite';
const db=new PGlite();
const userA='10000000-0000-4000-8000-000000000001', userB='20000000-0000-4000-8000-000000000002';
let wA,wB,accountA,jobA;
async function asUser(user){await db.exec(`reset role; set role authenticated; select set_config('request.jwt.claim.sub','${user}',false);`);}
async function admin(){await db.exec('reset role;');}
before(async()=>{
 await db.exec(`create role anon; create role authenticated; create role service_role bypassrls;
 create schema auth; create schema storage;
 create table auth.users(id uuid primary key);
 create function auth.uid() returns uuid language sql stable as $$select nullif(current_setting('request.jwt.claim.sub',true),'')::uuid$$;
 grant usage on schema public,auth,storage to authenticated,anon,service_role;
 grant execute on function auth.uid() to authenticated,anon,service_role;
 create table storage.buckets(id text primary key,name text,public boolean,file_size_limit bigint,allowed_mime_types text[]);
 create table storage.objects(id uuid default gen_random_uuid(),bucket_id text,name text,metadata jsonb);
 alter table storage.objects enable row level security;
 grant select,delete on storage.objects to authenticated;
 insert into auth.users values('${userA}'),('${userB}');`);
 await db.exec(await readFile(new URL('../supabase/migrations/001_studio.sql',import.meta.url),'utf8'));
 // pg_cron/pg_net are cloud extensions; compile the actual scheduler function
 // without installing extensions. The SQL policies/RPCs run on real PostgreSQL.
 const scheduler=await readFile(new URL('../supabase/migrations/002_cloud_scheduler.sql',import.meta.url),'utf8');
 await db.exec(scheduler.replace(/^create extension.*$/gm,''));
});
after(()=>db.close());
test('real PostgreSQL migration: bootstrap isolates users and is idempotent',async()=>{
 await asUser(userA);wA=(await db.query('select public.bootstrap_workspace() id')).rows[0].id;
 assert.equal((await db.query('select public.bootstrap_workspace() id')).rows[0].id,wA);
 await asUser(userB);wB=(await db.query('select public.bootstrap_workspace() id')).rows[0].id;
 assert.notEqual(wA,wB);assert.deepEqual((await db.query('select id from public.workspaces')).rows.map(r=>r.id),[wB]);
});
test('manages 25 accounts and rejects cross-workspace writes',async()=>{
 await asUser(userA);
 await db.query(`insert into public.accounts(workspace_id,handle) select $1,'channel_'||n from generate_series(1,25) n`,[wA]);
 const rows=(await db.query('select id from public.accounts')).rows;
 assert.equal(rows.length,25);accountA=rows[0].id;
 await asUser(userB);assert.equal((await db.query('select * from public.accounts')).rows.length,0);
 await assert.rejects(db.query('insert into public.accounts(workspace_id,handle) values($1,$2)',[wA,'foreign_channel']),/row-level security/);
 await assert.rejects(db.query(`update public.workspaces set owner_id=$1 where id=$2`,[userB,wB]),/permission denied/);
});
test('authenticated clients cannot forge statuses, elevate roles or claim jobs',async()=>{
 await asUser(userA);
 assert.equal((await db.query('select public.enqueue_jobs($1,$2,$3) n',[wA,[accountA],'Ba mẹo học tập'])).rows[0].n,1);
 jobA=(await db.query('select id from public.jobs')).rows[0].id;
 await assert.rejects(db.query('update public.jobs set status=$1 where id=$2',['completed',jobA]),/permission denied/);
 await assert.rejects(db.exec('select public.claim_job()'),/permission denied/);
 await assert.rejects(db.query(`insert into public.memberships values($1,$2,'owner')`,[wB,userA]),/permission denied/);
 await asUser(userB);
 await assert.rejects(db.query('select public.enqueue_jobs($1,$2,$3)',[wB,[accountA],'Foreign account']),/Kênh/);
 await assert.rejects(db.query(`select public.control_job($1,'cancel')`,[jobA]),/Không có quyền/);
 assert.equal((await db.query('select * from public.jobs')).rows.length,0);
});
test('worker claims once, recovers expired leases and rejects stale completion',async()=>{
 await admin();let j=(await db.query('select public.claim_job() j')).rows[0].j;
 assert.equal(j.id,jobA);assert.equal(j.attempts,1);const stale=j.lease_token;
 assert.equal((await db.query('select public.claim_job() j')).rows[0].j,null);
 await db.query(`update public.jobs set lease_until=now()-interval '1 minute' where id=$1`,[jobA]);
 j=(await db.query('select public.claim_job() j')).rows[0].j;
 assert.notEqual(j.lease_token,stale);assert.equal(j.attempts,2);
 assert.equal((await db.query(`select public.worker_progress($1,$2,'uploading','test',null) ok`,[jobA,stale])).rows[0].ok,false);
 const script={title:'Tiêu đề',caption:'Nội dung #hoc',scenes:[]};
 await db.query(`select public.worker_progress($1,$2,'uploading','test',$3)`,[jobA,j.lease_token,JSON.stringify(script)]);
 const path=`${wA}/${jobA}/${j.lease_token}.mp4`;
 await assert.rejects(db.query('select public.complete_job($1,$2,$3,1000,15)',[jobA,j.lease_token,'foreign/video.mp4']),/Invalid storage path/);
 assert.equal((await db.query('select public.complete_job($1,$2,$3,1000,15) ok',[jobA,j.lease_token,path])).rows[0].ok,true);
 assert.equal((await db.query('select public.complete_job($1,$2,$3,1000,15) ok',[jobA,j.lease_token,path])).rows[0].ok,true);
 assert.equal((await db.query('select public.completion_receipt($1,$2) ok',[jobA,j.lease_token])).rows[0].ok,true);
 await db.query(`insert into storage.objects(bucket_id,name,metadata) values('studio-videos',$1,'{"size":1000}')`,[path]);
 await asUser(userB);assert.equal((await db.query('select * from public.videos')).rows.length,0);assert.equal((await db.query('select * from storage.objects')).rows.length,0);
 await asUser(userA);assert.equal((await db.query('select * from storage.objects')).rows.length,1);
});
test('daily schedule materialization is idempotent and Vietnamese timezone is correct',async()=>{
 await asUser(userA);
 const next=(await db.query(`select public.next_daily('Asia/Ho_Chi_Minh','08:00','2026-12-03T00:00:00Z')::text n`)).rows[0].n;
 assert.match(next,/2026-12-03 01:00:00/);
 await db.query(`insert into public.schedules(workspace_id,account_id,topic,local_time) values($1,$2,'Nội dung hằng ngày','08:00')`,[wA,accountA]);
 await admin();await db.query(`update public.schedules set next_run_at=now()-interval '1 minute'`);
 assert.equal((await db.query('select public.materialize_schedules() n')).rows[0].n,1);
 assert.equal((await db.query('select public.materialize_schedules() n')).rows[0].n,0);
 assert.equal((await db.query('select count(*)::int n from public.jobs where schedule_id is not null')).rows[0].n,1);
});
test('global daily and storage caps stop cloud work',async()=>{
 await admin();await db.exec('update public.worker_health set daily_limit=1');
 assert.equal((await db.query('select public.claim_job() j')).rows[0].j,null);
 await db.exec('update public.worker_health set daily_limit=30');
 await db.exec(`insert into storage.objects(bucket_id,name,metadata) values('other-bucket','large','{"size":740000000}')`);
 assert.equal((await db.query('select public.claim_job() j')).rows[0].j,null);
 await db.exec(`delete from storage.objects where name='large'`);
 const claimed=(await db.query('select public.claim_job() j')).rows[0].j;
 assert.ok(claimed?.id);
});
test('anonymous access cannot bootstrap or inspect the queue',async()=>{
 await db.exec('reset role;set role anon;');
 await assert.rejects(db.exec('select public.bootstrap_workspace()'),/permission denied/);
 await assert.rejects(db.exec('select * from public.jobs'),/permission denied/);
});

test('V4 additive migration preserves V3 records, schedules and private storage',async()=>{
 await admin();
 const before=await db.query('select id,topic,status,script from public.jobs order by id');
 const schedules=await db.query('select id,next_run_at from public.schedules order by id');
 await db.exec(await readFile(new URL('../supabase/migrations/003_ai_video_pro.sql',import.meta.url),'utf8'));
 assert.deepEqual((await db.query('select id,topic,status,script from public.jobs order by id')).rows,before.rows);
 assert.deepEqual((await db.query('select id,next_run_at from public.schedules order by id')).rows,schedules.rows);
 assert.equal((await db.query(`select bool_and(pipeline_version=3) ok from public.jobs`)).rows[0].ok,true);
 assert.equal((await db.query(`select public from storage.buckets where id='studio-videos'`)).rows[0].public,false);
});

test('V4 validates options, 90s, batch bounds and rejects privileged browser calls',async()=>{
 await asUser(userA);
 const settings={template:'science',resolution:'1080',voice_id:'female',speed:1,subtitles:true,music:true,media_source:'nasa',auto_idea:true};
 assert.equal((await db.query(`select public.enqueue_jobs_v4($1,$2,'Mặt Trời và Trái Đất','Khoa học',90,true,$3,2) n`,[wA,[accountA],JSON.stringify(settings)])).rows[0].n,2);
 for(const invalid of [{speed:0},{music:'yes'},{voice_id:'paid-service'},{api_key:'secret'}, {reference_urls:['http://127.0.0.1/']}]) {
  await assert.rejects(db.query(`select public.enqueue_jobs_v4($1,$2,'Invalid options','Khoa học',30,true,$3,1)`,[wA,[accountA],JSON.stringify(invalid)]),/Cấu hình/);
 }
 await assert.rejects(db.query(`select public.enqueue_jobs_v4($1,$2,'Batch overload','Khoa học',30,true,'{}',6)`,[wA,[accountA]]),/1–5/);
 await assert.rejects(db.query(`select public.enqueue_jobs_v4($1,$2,'Duplicate channel','Khoa học',30,true,'{}',1)`,[wA,[accountA,accountA]]),/Kênh trùng/);
 await assert.rejects(db.exec('select public.claim_job()'),/permission denied/);
 await assert.rejects(db.query(`select public.worker_quota_pause($1,$1)`,[jobA]),/permission denied/);
 await asUser(userB);
 await assert.rejects(db.query(`select public.enqueue_jobs_v4($1,$2,'Foreign job')`,[wA,[accountA]]),/Không có quyền/);
});

test('V4 schedule copies exact options, progress is monotonic and cooldown gates claim',async()=>{
 await asUser(userA);
 await db.query(`insert into public.schedules(workspace_id,account_id,topic,local_time,pipeline_version,options,duration)
 values($1,$2,'Tự động chủ đề mới','09:00',4,'{"template":"cosmos","auto_idea":true}',90)`,[wA,accountA]);
 await admin();
 await db.exec(`update public.schedules set next_run_at=now()-interval '1 minute' where pipeline_version=4;
 update public.jobs set status='cancelled',lease_token=null,lease_until=null where status in ('queued','generating','rendering','uploading');`);
 assert.equal((await db.query('select public.materialize_schedules() n')).rows[0].n,1);
 let job=(await db.query('select public.claim_job() j')).rows[0].j;
 assert.equal(job.pipeline_version,4);assert.equal(job.options.auto_idea,true);assert.ok(Array.isArray(job.recent_titles));
 await db.query(`select public.worker_progress_v4($1,$2,'rendering','scene',60,null)`,[job.id,job.lease_token]);
 await db.query(`select public.worker_progress_v4($1,$2,'rendering','scene',20,null)`,[job.id,job.lease_token]);
 assert.equal((await db.query('select progress from public.jobs where id=$1',[job.id])).rows[0].progress,60);
 await db.query(`select public.worker_quota_pause($1,$2)`,[job.id,job.lease_token]);
 await db.query(`select public.fail_job($1,$2,'API quota',true)`,[job.id,job.lease_token]);
 assert.equal((await db.query('select public.claim_job() j')).rows[0].j,null);
 await db.exec(`update public.worker_health set quota_until=null;update public.jobs set scheduled_for=now() where status='queued'`);
 job=(await db.query('select public.claim_job() j')).rows[0].j;
 await db.query(`select public.worker_progress_v4($1,$2,'uploading','save',95,'{"title":"Nguồn khoa học","caption":"Đã đối chiếu"}')`,[job.id,job.lease_token]);
 const path=`${wA}/${job.id}/${job.lease_token}.mp4`;
 assert.equal((await db.query(`select public.complete_job_v4($1,$2,$3,1000,90,'{"fps":30,"subtitles":{"srt":"test","ass":"test"}}') ok`,[job.id,job.lease_token,path])).rows[0].ok,true);
 const video=(await db.query('select * from public.videos where job_id=$1',[job.id])).rows[0];
 assert.equal(video.review_status,'pending');assert.equal(video.render_metadata.fps,30);
 await asUser(userB);await assert.rejects(db.query(`select public.review_video($1,'approved','')`,[video.id]),/Không có quyền/);
 await asUser(userA);await db.query(`select public.review_video($1,'approved','Đã kiểm tra')`,[video.id]);
 assert.equal((await db.query('select review_status from public.videos where id=$1',[video.id])).rows[0].review_status,'approved');
 assert.equal((await db.query('select public.regenerate_video($1) n',[video.id])).rows[0].n,1);
 assert.equal((await db.query('select count(*)::int n from public.videos where id=$1',[video.id])).rows[0].n,1);
});
