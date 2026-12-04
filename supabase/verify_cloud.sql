-- Run as project administrator. All test users/data are rolled back.
-- Does not call the renderer, send emails, claim jobs, or enable cron.
begin;
create temporary table studio_test_context (
 user_a uuid default gen_random_uuid(), user_b uuid default gen_random_uuid(),
 workspace_a uuid, workspace_b uuid, account_a uuid
);
insert into studio_test_context default values;
grant select, update on studio_test_context to authenticated;
insert into auth.users(id) select user_a from studio_test_context
 union all select user_b from studio_test_context;

do $$ begin
 if (select count(*) from pg_tables where schemaname='public'
  and tablename in ('workspaces','memberships','accounts','schedules','jobs','videos','job_attempts','worker_health')
  and rowsecurity) <> 8 then raise exception 'RLS must cover all eight Studio tables'; end if;
 if not exists(select 1 from storage.buckets where id='studio-videos'
  and public=false and file_size_limit=20000000) then raise exception 'Private bucket configuration failed'; end if;
 if has_function_privilege('authenticated','public.claim_job()','execute')
  or has_function_privilege('anon','public.bootstrap_workspace()','execute')
  or has_function_privilege('authenticated','public.cloud_tick()','execute') then
  raise exception 'Cloud function grants are unsafe'; end if;
end $$;

set local role authenticated;
select set_config('request.jwt.claim.sub',(select user_a::text from studio_test_context),true);
update studio_test_context set workspace_a=public.bootstrap_workspace();
insert into public.accounts(workspace_id,handle)
 select workspace_a,'cloud_test_'||n from studio_test_context,generate_series(1,25) n;
update studio_test_context set account_a=(select id from public.accounts limit 1);
do $$ begin
 if (select count(*) from public.accounts) <> 25 then raise exception 'Cannot manage 25 accounts'; end if;
 if public.bootstrap_workspace() <> (select workspace_a from studio_test_context) then
  raise exception 'Bootstrap is not idempotent'; end if;
 perform public.enqueue_jobs((select workspace_a from studio_test_context),
  array[(select account_a from studio_test_context)],'Kiểm tra RLS cloud');
 begin
  update public.jobs set status='completed';
  raise exception 'Client changed job status';
 exception when insufficient_privilege then null; end;
end $$;

select set_config('request.jwt.claim.sub',(select user_b::text from studio_test_context),true);
update studio_test_context set workspace_b=public.bootstrap_workspace();
do $$ begin
 if exists(select 1 from public.accounts) or exists(select 1 from public.jobs)
  or (select count(*) from public.workspaces) <> 1 then
  raise exception 'Cross-user data isolation failed'; end if;
 begin
  insert into public.accounts(workspace_id,handle)
   select workspace_a,'cross_user' from studio_test_context;
  raise exception 'Cross-user write was allowed';
 exception when insufficient_privilege then null; end;
 begin
  insert into public.memberships(workspace_id,user_id,role)
   select workspace_a,user_b,'owner' from studio_test_context;
  raise exception 'Membership escalation was allowed';
 exception when insufficient_privilege then null; end;
end $$;
reset role;
rollback;
