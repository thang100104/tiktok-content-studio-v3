-- V4 additive upgrade. Apply only after staging tests and explicit production approval.
-- No user/account/schedule/video rows are deleted. V3 functions remain compatible.
begin;
alter table public.jobs add column pipeline_version integer not null default 3 check(pipeline_version in (3,4)),
 add column options jsonb not null default '{}', add column progress integer not null default 0 check(progress between 0 and 100);
alter table public.schedules add column pipeline_version integer not null default 3 check(pipeline_version in (3,4)),
 add column options jsonb not null default '{}';
alter table public.videos add column render_metadata jsonb not null default '{}',
 add column review_status text not null default 'pending' check(review_status in ('pending','approved','changes_requested')),
 add column review_notes text not null default '' check(length(review_notes)<=1000);
alter table public.worker_health add column quota_until timestamptz;
alter table public.jobs drop constraint jobs_duration_check;
alter table public.jobs add constraint jobs_duration_check check(duration in (15,30,45,60,90));
alter table public.schedules drop constraint schedules_duration_check;
alter table public.schedules add constraint schedules_duration_check check(duration in (15,30,45,60,90));

create function public.valid_video_options(o jsonb) returns boolean
language plpgsql immutable set search_path='' as $$
declare u jsonb;
begin
 if jsonb_typeof(o)<>'object' or octet_length(o::text)>6000 then return false; end if;
 if (o - array['template','resolution','media_source','voice_id','speed','narrative','music','subtitles','auto_idea','reference_urls']) <> '{}'::jsonb then return false; end if;
 if o ? 'template' and not coalesce(o->>'template'=any(array['cosmos','facts','nature','history','science','fiction','motivation','technology','life','world']),false) then return false; end if;
 if o ? 'resolution' and not coalesce(o->>'resolution'=any(array['auto','1080','720']),false) then return false; end if;
 if o ? 'media_source' and not coalesce(o->>'media_source'=any(array['auto','nasa','commons','pexels','pixabay']),false) then return false; end if;
 if o ? 'voice_id' and not coalesce(o->>'voice_id'=any(array['female','male','espeak']),false) then return false; end if;
 if o ? 'narrative' and not coalesce(o->>'narrative'=any(array['documentary','mystery','story','knowledge']),false) then return false; end if;
 if o ? 'speed' then
  if jsonb_typeof(o->'speed')<>'number' then return false; end if;
  if not (o->>'speed')::numeric between 0.8 and 1.2 then return false; end if;
 end if;
 if o ? 'music' and jsonb_typeof(o->'music')<>'boolean' then return false; end if;
 if o ? 'subtitles' and jsonb_typeof(o->'subtitles')<>'boolean' then return false; end if;
 if o ? 'auto_idea' and jsonb_typeof(o->'auto_idea')<>'boolean' then return false; end if;
 if o ? 'reference_urls' then
  if jsonb_typeof(o->'reference_urls')<>'array' then return false; end if;
  if jsonb_array_length(o->'reference_urls')>3 then return false; end if;
  for u in select value from jsonb_array_elements(o->'reference_urls') loop
   if jsonb_typeof(u)<>'string' or length(u#>>'{}')>500 or (u#>>'{}') !~ '^https://(science\.nasa\.gov|www\.nasa\.gov|spaceplace\.nasa\.gov|soho\.nascom\.nasa\.gov|imagine\.gsfc\.nasa\.gov|www\.esa\.int|www\.noaa\.gov|oceanservice\.noaa\.gov|www\.nist\.gov|www\.who\.int)/[^?#]*$' then return false; end if;
  end loop;
 end if;
 return true;
end $$;
alter table public.jobs add constraint job_video_options check(public.valid_video_options(options));
alter table public.schedules add constraint schedule_video_options check(public.valid_video_options(options));

create function public.enqueue_jobs_v4(w uuid, account_ids uuid[], topic_text text,
 style_text text default 'Thuyết minh khoa học', seconds integer default 30, with_voice boolean default true,
 video_options jsonb default '{}', copies integer default 1)
returns integer language plpgsql security definer set search_path='' as $$
declare n integer; a uuid;
begin
 if not public.has_role(w,array['owner','admin','editor']) then raise exception 'Không có quyền'; end if;
 perform pg_advisory_xact_lock(hashtext(w::text));
 if copies is null or copies not between 1 and 5 or cardinality(account_ids) is null or cardinality(account_ids) not between 1 and 100 then raise exception 'Chọn 1–100 kênh, 1–5 video mỗi kênh'; end if;
 if not public.valid_video_options(video_options) then raise exception 'Cấu hình video không hợp lệ'; end if;
 select count(distinct x)::integer into n from unnest(account_ids) x;
 if n<>cardinality(account_ids) then raise exception 'Kênh trùng hoặc không hợp lệ'; end if;
 if (select count(*) from public.jobs where workspace_id=w and status in ('queued','generating','rendering','uploading'))+n*copies>100 then raise exception 'Hàng đợi tối đa 100 video'; end if;
 foreach a in array account_ids loop
  if not exists(select 1 from public.accounts where id=a and workspace_id=w and active) then raise exception 'Kênh không hợp lệ hoặc đã tạm dừng'; end if;
 end loop;
 insert into public.jobs(workspace_id,account_id,topic,style,duration,voice,pipeline_version,options)
 select w,ids.account_id,trim(topic_text),style_text,seconds,with_voice,4,video_options from unnest(account_ids) as ids(account_id) cross join generate_series(1,copies);
 return n*copies;
end $$;

-- Preserve schedule options/version at materialization; keep all existing times.
create or replace function public.materialize_schedules() returns integer
language plpgsql security definer set search_path='' as $$
declare s public.schedules; n integer:=0;
begin
 perform pg_advisory_xact_lock(hashtext('studio-schedules'));
 for s in select sc.* from public.schedules sc join public.workspaces w on w.id=sc.workspace_id
  join public.accounts a on a.id=sc.account_id where sc.enabled and sc.next_run_at<=now() and not w.paused and a.active
  order by sc.next_run_at limit 100 for update of sc skip locked
 loop
  perform pg_advisory_xact_lock(hashtext(s.workspace_id::text));
  if (select count(*) from public.jobs where workspace_id=s.workspace_id and status in ('queued','generating','rendering','uploading'))<100 then
   insert into public.jobs(workspace_id,account_id,schedule_id,scheduled_for,topic,style,duration,voice,pipeline_version,options)
   values(s.workspace_id,s.account_id,s.id,s.next_run_at,s.topic,s.style,s.duration,s.voice,s.pipeline_version,s.options)
   on conflict(schedule_id,scheduled_for) do nothing;
   update public.schedules set next_run_at=public.next_daily(s.timezone,s.local_time,now()) where id=s.id;
   n:=n+1;
  end if;
 end loop;
 return n;
end $$;

alter function public.claim_job() rename to claim_job_v3_base;
create function public.claim_job() returns jsonb
language plpgsql security definer set search_path='' as $$
declare result jsonb;
begin
 perform pg_advisory_xact_lock(hashtext('studio-claim'));
 if exists(select 1 from public.worker_health where id=1 and quota_until>now()) then return null; end if;
 result:=public.claim_job_v3_base();
 if result is null then return null; end if;
 update public.jobs set progress=5 where id=(result->>'id')::uuid;
 return result || jsonb_build_object('niche',(select niche from public.accounts where id=(result->>'account_id')::uuid),
  'recent_titles',coalesce((select jsonb_agg(title) from (select title from public.videos where account_id=(result->>'account_id')::uuid order by created_at desc limit 40) t),'[]'::jsonb));
end $$;

create function public.worker_progress_v4(j uuid, token uuid, state text, detail text, percent integer, content jsonb default null)
returns boolean language plpgsql security definer set search_path='' as $$
begin
 if percent not between 0 and 99 then raise exception 'Invalid progress'; end if;
 if not public.worker_progress(j,token,state,detail,content) then return false; end if;
 update public.jobs set progress=greatest(progress,percent) where id=j;
 return true;
end $$;

create function public.complete_job_v4(j uuid, token uuid, object_path text, file_bytes bigint, actual_duration numeric, metadata jsonb)
returns boolean language plpgsql security definer set search_path='' as $$
begin
 if jsonb_typeof(metadata)<>'object' or octet_length(metadata::text)>200000 then raise exception 'Invalid metadata'; end if;
 if not public.complete_job(j,token,object_path,file_bytes,actual_duration) then return false; end if;
 update public.videos set render_metadata=metadata where job_id=j;
 update public.jobs set progress=100 where id=j;
 return true;
end $$;

create function public.worker_quota_pause(j uuid, token uuid) returns void
language plpgsql security definer set search_path='' as $$
begin
 if not exists(select 1 from public.jobs where id=j and lease_token=token and lease_until>now()) then return; end if;
 update public.worker_health set quota_until=now()+interval '1 hour',last_error='API đã chạm hạn mức. Tự dừng nhận việc trong một giờ; không chuyển model trả phí.' where id=1;
end $$;

create function public.review_video(v uuid, decision text, notes text default '') returns void
language plpgsql security definer set search_path='' as $$
declare w uuid;
begin
 select workspace_id into w from public.videos where id=v;
 if not public.has_role(w,array['owner','admin','editor']) then raise exception 'Không có quyền'; end if;
 if decision not in ('pending','approved','changes_requested') or notes is null or length(notes)>1000 then raise exception 'Nội dung duyệt không hợp lệ'; end if;
 update public.videos set review_status=decision,review_notes=notes where id=v;
end $$;

create function public.regenerate_video(v uuid) returns integer
language plpgsql security definer set search_path='' as $$
declare jb public.jobs;
begin
 select j.* into jb from public.jobs j join public.videos x on x.job_id=j.id where x.id=v;
 if not public.has_role(jb.workspace_id,array['owner','admin','editor']) then raise exception 'Không có quyền'; end if;
 return public.enqueue_jobs_v4(jb.workspace_id,array[jb.account_id],jb.topic,jb.style,jb.duration,jb.voice,jb.options,1);
end $$;

-- Early quota gate prevents cron repeatedly waking a quota-exhausted Free worker.
alter function public.cloud_tick() rename to cloud_tick_v3_base;
create function public.cloud_tick() returns void
language plpgsql security definer set search_path='' as $$
begin
 if exists(select 1 from public.worker_health where id=1 and quota_until>now()) then return; end if;
 perform public.cloud_tick_v3_base();
end $$;

grant insert(pipeline_version,options) on public.schedules to authenticated;
grant update(pipeline_version,options) on public.schedules to authenticated;
revoke all on function public.valid_video_options(jsonb),public.enqueue_jobs_v4(uuid,uuid[],text,text,integer,boolean,jsonb,integer),public.claim_job(),public.worker_progress_v4(uuid,uuid,text,text,integer,jsonb),public.complete_job_v4(uuid,uuid,text,bigint,numeric,jsonb),public.worker_quota_pause(uuid,uuid),public.review_video(uuid,text,text),public.regenerate_video(uuid),public.cloud_tick() from public,anon,authenticated;
grant execute on function public.valid_video_options(jsonb) to authenticated,service_role;
grant execute on function public.enqueue_jobs_v4(uuid,uuid[],text,text,integer,boolean,jsonb,integer),public.review_video(uuid,text,text),public.regenerate_video(uuid) to authenticated;
grant execute on function public.claim_job(),public.worker_progress_v4(uuid,uuid,text,text,integer,jsonb),public.complete_job_v4(uuid,uuid,text,bigint,numeric,jsonb),public.worker_quota_pause(uuid,uuid) to service_role;
commit;
