-- Apply once in the SQL Editor of project qtwgpgmaphiyearlhkbc.
begin;
create table public.workspaces (
 id uuid primary key default gen_random_uuid(), owner_id uuid not null unique references auth.users(id),
 name text not null default 'Studio của tôi' check(length(name) between 1 and 100),
 paused boolean not null default false, daily_limit integer not null default 10 check(daily_limit between 1 and 30),
 created_at timestamptz not null default now()
);
create table public.memberships (
 workspace_id uuid references public.workspaces(id) on delete cascade,
 user_id uuid references auth.users(id) on delete cascade,
 role text not null check(role in ('owner','admin','editor','viewer')),
 primary key(workspace_id,user_id)
);
create or replace function public.has_role(w uuid, roles text[] default array['owner','admin','editor','viewer'])
returns boolean language sql stable security definer set search_path = '' as $$
 select exists(select 1 from public.memberships where workspace_id=w and user_id=auth.uid() and role=any(roles))
$$;
create table public.accounts (
 id uuid primary key default gen_random_uuid(), workspace_id uuid not null references public.workspaces(id) on delete cascade,
 handle text not null check(handle ~ '^[A-Za-z0-9_.]{2,24}$'),
 niche text not null default 'Kiến thức' check(length(niche)<=120),
 active boolean not null default true, created_at timestamptz not null default now(),
 unique(workspace_id,handle), unique(workspace_id,id)
);
create table public.schedules (
 id uuid primary key default gen_random_uuid(), workspace_id uuid not null references public.workspaces(id),
 account_id uuid not null, topic text not null check(length(topic) between 3 and 1000),
 style text not null default 'Chia sẻ kiến thức' check(length(style)<=100),
 duration integer not null default 30 check(duration in (15,30,45,60)), voice boolean not null default true,
 local_time time not null, timezone text not null default 'Asia/Ho_Chi_Minh',
 next_run_at timestamptz not null default now(), enabled boolean not null default true,
 created_at timestamptz not null default now(),
 foreign key(workspace_id,account_id) references public.accounts(workspace_id,id)
);
create table public.jobs (
 id uuid primary key default gen_random_uuid(), workspace_id uuid not null references public.workspaces(id),
 account_id uuid not null, schedule_id uuid references public.schedules(id) on delete set null,
 scheduled_for timestamptz not null default now(), topic text not null check(length(topic) between 3 and 1000),
 style text not null default 'Chia sẻ kiến thức' check(length(style)<=100),
 duration integer not null default 30 check(duration in (15,30,45,60)), voice boolean not null default true,
 status text not null default 'queued' check(status in ('queued','generating','rendering','uploading','completed','failed','cancelled')),
 step text not null default 'Đang chờ cloud', attempts integer not null default 0,
 script jsonb, error text, lease_token uuid, lease_until timestamptz, finished_at timestamptz,
 created_at timestamptz not null default now(),
 foreign key(workspace_id,account_id) references public.accounts(workspace_id,id),
 unique(schedule_id,scheduled_for)
);
create index jobs_due_idx on public.jobs(status,scheduled_for);
create index jobs_workspace_idx on public.jobs(workspace_id,created_at desc);
create index schedules_due_idx on public.schedules(next_run_at) where enabled;
create table public.videos (
 id uuid primary key default gen_random_uuid(), job_id uuid not null unique references public.jobs(id),
 workspace_id uuid not null references public.workspaces(id), account_id uuid not null,
 title text not null, caption text not null, storage_path text not null unique,
 bytes bigint not null check(bytes between 1 and 20000000), duration numeric not null,
 created_at timestamptz not null default now(),
 foreign key(workspace_id,account_id) references public.accounts(workspace_id,id)
);
create table public.job_attempts (
 id bigint generated always as identity primary key, job_id uuid not null references public.jobs(id),
 workspace_id uuid not null references public.workspaces(id), started_at timestamptz not null default now()
);
create index attempt_usage_idx on public.job_attempts(started_at,workspace_id);
create table public.worker_health (
 id integer primary key check(id=1), heartbeat_at timestamptz, last_error text,
 paused boolean not null default false, daily_limit integer not null default 20 check(daily_limit between 1 and 30),
 storage_limit bigint not null default 750000000 check(storage_limit between 20000000 and 750000000)
);
insert into public.worker_health(id) values(1);

create or replace function public.bootstrap_workspace() returns uuid
language plpgsql security definer set search_path='' as $$
declare w uuid;
begin
 if auth.uid() is null then raise exception 'Chưa đăng nhập'; end if;
 insert into public.workspaces(owner_id) values(auth.uid()) on conflict(owner_id) do nothing;
 select id into w from public.workspaces where owner_id=auth.uid();
 insert into public.memberships values(w,auth.uid(),'owner') on conflict do nothing;
 return w;
end $$;

create or replace function public.next_daily(tz text, clock time, after_time timestamptz)
returns timestamptz language plpgsql stable set search_path='' as $$
declare candidate timestamptz;
begin
 if not exists(select 1 from pg_catalog.pg_timezone_names where name=tz) then raise exception 'Múi giờ không hợp lệ'; end if;
 candidate := ((after_time at time zone tz)::date + clock) at time zone tz;
 if candidate <= after_time then candidate := (((after_time at time zone tz)::date+1) + clock) at time zone tz; end if;
 return candidate;
end $$;
create or replace function public.set_schedule_time() returns trigger
language plpgsql set search_path='' as $$
begin
 new.next_run_at := public.next_daily(new.timezone,new.local_time,now());
 return new;
end $$;
create trigger schedule_clock before insert or update of local_time,timezone,enabled on public.schedules
for each row execute function public.set_schedule_time();

create or replace function public.enqueue_jobs(w uuid, account_ids uuid[], topic_text text,
 style_text text default 'Chia sẻ kiến thức', seconds integer default 30, with_voice boolean default true)
returns integer language plpgsql security definer set search_path='' as $$
declare n integer;
begin
 if not public.has_role(w,array['owner','admin','editor']) then raise exception 'Không có quyền'; end if;
 perform pg_advisory_xact_lock(hashtext(w::text));
 if cardinality(account_ids) not between 1 and 100 then raise exception 'Chọn từ 1 đến 100 kênh'; end if;
 if (select count(*) from public.jobs where workspace_id=w and status in ('queued','generating','rendering','uploading'))+cardinality(account_ids)>100 then
  raise exception 'Hàng đợi tối đa 100 video. Hãy chờ xử lý.';
 end if;
 if exists(select 1 from unnest(account_ids) a where not exists(select 1 from public.accounts where id=a and workspace_id=w and active)) then
  raise exception 'Kênh không hợp lệ hoặc đã tạm dừng';
 end if;
 insert into public.jobs(workspace_id,account_id,topic,style,duration,voice)
 select w,a,trim(topic_text),style_text,seconds,with_voice from (select distinct unnest(account_ids) a) ids;
 get diagnostics n=row_count;
 return n;
end $$;

create or replace function public.control_job(j uuid, action text) returns void
language plpgsql security definer set search_path='' as $$
declare row public.jobs;
begin
 select * into row from public.jobs where id=j;
 if not public.has_role(row.workspace_id,array['owner','admin','editor']) then raise exception 'Không có quyền'; end if;
 perform pg_advisory_xact_lock(hashtext(row.workspace_id::text));
 select * into row from public.jobs where id=j for update;
 if action='cancel' and row.status in ('queued','generating','rendering','uploading') then
  update public.jobs set status='cancelled',step='Đã hủy',lease_token=null,lease_until=null,finished_at=now() where id=j;
 elsif action='retry' and row.status in ('failed','cancelled') then
  if (select count(*) from public.jobs where workspace_id=row.workspace_id and status in ('queued','generating','rendering','uploading'))>=100 then raise exception 'Hàng đợi đã đầy'; end if;
  update public.jobs set status='queued',step='Đợi chạy lại',attempts=0,error=null,scheduled_for=now(),finished_at=null where id=j;
 else raise exception 'Không thể thực hiện ở trạng thái này'; end if;
end $$;

-- Cloud-only functions. Browser roles cannot claim jobs or read service configuration.
create or replace function public.materialize_schedules() returns integer
language plpgsql security definer set search_path='' as $$
declare s public.schedules; n integer:=0;
begin
 perform pg_advisory_xact_lock(hashtext('studio-schedules'));
 for s in select sc.* from public.schedules sc join public.workspaces w on w.id=sc.workspace_id
  join public.accounts a on a.id=sc.account_id
  where sc.enabled and sc.next_run_at<=now() and not w.paused and a.active
  order by sc.next_run_at limit 100 for update of sc skip locked
 loop
  perform pg_advisory_xact_lock(hashtext(s.workspace_id::text));
  if (select count(*) from public.jobs where workspace_id=s.workspace_id and status in ('queued','generating','rendering','uploading'))<100 then
   insert into public.jobs(workspace_id,account_id,schedule_id,scheduled_for,topic,style,duration,voice)
   values(s.workspace_id,s.account_id,s.id,s.next_run_at,s.topic,s.style,s.duration,s.voice)
   on conflict(schedule_id,scheduled_for) do nothing;
   update public.schedules set next_run_at=public.next_daily(s.timezone,s.local_time,now()) where id=s.id;
   n:=n+1;
  end if;
 end loop;
 return n;
end $$;

create or replace function public.storage_bytes() returns bigint
language sql stable security definer set search_path='' as $$
 select coalesce(sum((metadata->>'size')::bigint),0)::bigint from storage.objects
$$;
create or replace function public.claim_job() returns jsonb
language plpgsql security definer set search_path='' as $$
declare j public.jobs; token uuid:=gen_random_uuid(); config public.worker_health;
begin
 perform pg_advisory_xact_lock(hashtext('studio-claim'));
 update public.worker_health set heartbeat_at=now() where id=1;
 update public.jobs set status=case when attempts<3 then 'queued' else 'failed' end,
  step='Worker bị ngắt, đã thu hồi tác vụ',lease_token=null,lease_until=null,
  error='Worker hết thời gian giữ tác vụ',scheduled_for=now()
  where status in ('generating','rendering','uploading') and lease_until<now();
 select * into config from public.worker_health where id=1;
 if config.paused or exists(select 1 from public.jobs where status in ('generating','rendering','uploading')) then return null; end if;
 if (select count(*) from public.job_attempts where started_at>=date_trunc('day',now() at time zone 'UTC') at time zone 'UTC')>=config.daily_limit then return null; end if;
 if public.storage_bytes()+20000000>config.storage_limit then
  update public.worker_health set last_error='Kho gần đầy. Tải xuống và xóa video cũ.' where id=1; return null;
 end if;
 select jb.* into j from public.jobs jb join public.workspaces w on w.id=jb.workspace_id
  join public.accounts a on a.id=jb.account_id
  where jb.status='queued' and jb.scheduled_for<=now() and jb.attempts<3 and not w.paused and a.active
  and (select count(*) from public.job_attempts x where x.workspace_id=w.id and x.started_at>=date_trunc('day',now() at time zone 'UTC') at time zone 'UTC')<w.daily_limit
  order by jb.scheduled_for,jb.created_at limit 1 for update of jb skip locked;
 if j.id is null then return null; end if;
 update public.jobs set status='generating',step='Gemini đang viết kịch bản',attempts=attempts+1,
  lease_token=token,lease_until=now()+interval '12 minutes',error=null where id=j.id returning * into j;
 insert into public.job_attempts(job_id,workspace_id) values(j.id,j.workspace_id);
 update public.worker_health set last_error=null where id=1;
 return to_jsonb(j);
end $$;

create or replace function public.worker_progress(j uuid, token uuid, state text, detail text, content jsonb default null)
returns boolean language plpgsql security definer set search_path='' as $$
begin
 if state not in ('generating','rendering','uploading') then raise exception 'Invalid state'; end if;
 update public.jobs set status=state,step=left(detail,200),script=coalesce(content,script),lease_until=now()+interval '12 minutes'
  where id=j and lease_token=token and lease_until>now() and status in ('generating','rendering','uploading');
 if not found then return false; end if;
 update public.worker_health set heartbeat_at=now() where id=1;
 return true;
end $$;

create or replace function public.complete_job(j uuid, token uuid, object_path text, file_bytes bigint, actual_duration numeric)
returns boolean language plpgsql security definer set search_path='' as $$
declare row public.jobs;
begin
 if exists(select 1 from public.videos where job_id=j and storage_path=object_path) then return true; end if;
 select * into row from public.jobs where id=j and lease_token=token and lease_until>now()
  and status='uploading' for update;
 if row.id is null then return false; end if;
 if object_path <> row.workspace_id::text||'/'||row.id::text||'/'||token::text||'.mp4' then raise exception 'Invalid storage path'; end if;
 insert into public.videos(job_id,workspace_id,account_id,title,caption,storage_path,bytes,duration)
 values(row.id,row.workspace_id,row.account_id,row.script->>'title',row.script->>'caption',object_path,file_bytes,actual_duration);
 update public.jobs set status='completed',step='Video sẵn sàng',finished_at=now(),lease_token=null,lease_until=null where id=j;
 return true;
end $$;

create or replace function public.completion_receipt(j uuid, token uuid) returns boolean
language sql stable security definer set search_path='' as $$
 select exists(select 1 from public.videos where job_id=j and storage_path=workspace_id::text||'/'||j::text||'/'||token::text||'.mp4')
$$;
revoke all on function public.completion_receipt(uuid,uuid) from public,anon,authenticated;
grant execute on function public.completion_receipt(uuid,uuid) to service_role;

create or replace function public.fail_job(j uuid, token uuid, reason text, retryable boolean default true)
returns void language plpgsql security definer set search_path='' as $$
begin
 update public.jobs set status=case when retryable and attempts<3 then 'queued' else 'failed' end,
 step=case when retryable and attempts<3 then 'Chờ thử lại' else 'Cần kiểm tra' end,
 error=left(reason,300),scheduled_for=now()+make_interval(mins=>least(60,5*attempts*attempts)),
 lease_token=null,lease_until=null where id=j and lease_token=token;
 update public.worker_health set last_error=left(reason,300),heartbeat_at=now() where id=1;
end $$;

alter table public.workspaces enable row level security;
alter table public.memberships enable row level security;
alter table public.accounts enable row level security;
alter table public.schedules enable row level security;
alter table public.jobs enable row level security;
alter table public.videos enable row level security;
alter table public.job_attempts enable row level security;
alter table public.worker_health enable row level security;
create policy workspace_read on public.workspaces for select to authenticated using(public.has_role(id));
create policy workspace_edit on public.workspaces for update to authenticated using(public.has_role(id,array['owner','admin'])) with check(public.has_role(id,array['owner','admin']));
create policy member_read on public.memberships for select to authenticated using(public.has_role(workspace_id));
create policy account_read on public.accounts for select to authenticated using(public.has_role(workspace_id));
create policy account_write on public.accounts for all to authenticated using(public.has_role(workspace_id,array['owner','admin','editor'])) with check(public.has_role(workspace_id,array['owner','admin','editor']));
create policy schedule_read on public.schedules for select to authenticated using(public.has_role(workspace_id));
create policy schedule_write on public.schedules for all to authenticated using(public.has_role(workspace_id,array['owner','admin','editor'])) with check(public.has_role(workspace_id,array['owner','admin','editor']));
create policy job_read on public.jobs for select to authenticated using(public.has_role(workspace_id));
create policy video_read on public.videos for select to authenticated using(public.has_role(workspace_id));
create policy video_delete on public.videos for delete to authenticated using(public.has_role(workspace_id,array['owner','admin','editor']));
create policy attempts_read on public.job_attempts for select to authenticated using(public.has_role(workspace_id));
create policy health_read on public.worker_health for select to authenticated using(true);

create or replace function public.workspace_storage_usage(w uuid) returns bigint
language sql stable security definer set search_path='' as $$
 select coalesce(sum(bytes),0)::bigint from public.videos where workspace_id=w and public.has_role(w)
$$;
revoke all on function public.workspace_storage_usage(uuid) from public,anon;
grant execute on function public.workspace_storage_usage(uuid) to authenticated;

revoke all on public.workspaces,public.memberships,public.accounts,public.schedules,public.jobs,public.videos,public.job_attempts,public.worker_health from anon,authenticated;
grant select on public.workspaces,public.memberships,public.accounts,public.schedules,public.jobs,public.videos,public.job_attempts,public.worker_health to authenticated;
grant update(name,paused,daily_limit) on public.workspaces to authenticated;
grant insert,delete on public.accounts,public.schedules to authenticated;
grant update(handle,niche,active) on public.accounts to authenticated;
grant update(topic,style,duration,voice,local_time,timezone,enabled) on public.schedules to authenticated;
grant delete on public.videos to authenticated;
grant all on public.workspaces,public.memberships,public.accounts,public.schedules,public.jobs,public.videos,public.job_attempts,public.worker_health to service_role;
grant usage,select on sequence public.job_attempts_id_seq to service_role;

revoke all on function public.has_role(uuid,text[]),public.bootstrap_workspace(),public.next_daily(text,time,timestamptz),public.set_schedule_time(),public.enqueue_jobs(uuid,uuid[],text,text,integer,boolean),public.control_job(uuid,text),public.materialize_schedules(),public.storage_bytes(),public.claim_job(),public.worker_progress(uuid,uuid,text,text,jsonb),public.complete_job(uuid,uuid,text,bigint,numeric),public.fail_job(uuid,uuid,text,boolean) from public,anon,authenticated;
grant execute on function public.has_role(uuid,text[]),public.bootstrap_workspace(),public.enqueue_jobs(uuid,uuid[],text,text,integer,boolean),public.control_job(uuid,text),public.next_daily(text,time,timestamptz) to authenticated;
grant execute on function public.materialize_schedules(),public.storage_bytes(),public.claim_job(),public.worker_progress(uuid,uuid,text,text,jsonb),public.complete_job(uuid,uuid,text,bigint,numeric),public.fail_job(uuid,uuid,text,boolean) to service_role;

insert into storage.buckets(id,name,public,file_size_limit,allowed_mime_types)
values('studio-videos','studio-videos',false,20000000,array['video/mp4']) on conflict(id) do nothing;
create policy studio_video_read on storage.objects for select to authenticated using(
 bucket_id='studio-videos' and exists(select 1 from public.videos v where v.storage_path=name and public.has_role(v.workspace_id))
);
create policy studio_video_delete on storage.objects for delete to authenticated using(
 bucket_id='studio-videos' and exists(select 1 from public.videos v where v.storage_path=name and public.has_role(v.workspace_id,array['owner','admin','editor']))
);
commit;
