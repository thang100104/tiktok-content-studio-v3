-- Does not enable automation until secrets are added and enable_cloud.sql is run.
create extension if not exists pg_cron with schema pg_catalog;
create extension if not exists pg_net with schema extensions;

create or replace function public.cloud_tick() returns void
language plpgsql security definer set search_path='' as $$
declare endpoint text; secret text; cfg public.worker_health;
begin
 select * into cfg from public.worker_health where id=1;
 if cfg.paused then return; end if;
 perform public.materialize_schedules();
 if (select count(*) from public.job_attempts where started_at>=date_trunc('day',now() at time zone 'UTC') at time zone 'UTC')>=cfg.daily_limit then return; end if;
 if public.storage_bytes()+20000000>cfg.storage_limit then return; end if;
 -- Wake only for real due work; no artificial keep-alive requests.
 if not exists(select 1 from public.jobs j join public.workspaces w on w.id=j.workspace_id
  join public.accounts a on a.id=j.account_id where not w.paused and a.active
  and (select count(*) from public.job_attempts t where t.workspace_id=w.id and t.started_at>=date_trunc('day',now() at time zone 'UTC') at time zone 'UTC')<w.daily_limit
  and ((j.status='queued' and j.attempts<3 and j.scheduled_for<=now())
   or (j.status in ('generating','rendering','uploading') and j.lease_until<now()))) then return; end if;
 if exists(select 1 from public.jobs where status in ('generating','rendering','uploading') and lease_until>now()) then return; end if;
 select decrypted_secret into endpoint from vault.decrypted_secrets where name='studio_worker_url' limit 1;
 select decrypted_secret into secret from vault.decrypted_secrets where name='studio_worker_secret' limit 1;
 if endpoint is null or secret is null then return; end if;
 if endpoint !~ '^https://[a-z0-9-]+\.onrender\.com/tick$' then raise exception 'Worker URL phải là HTTPS onrender.com/tick'; end if;
 perform net.http_post(url=>endpoint,headers=>jsonb_build_object('Content-Type','application/json','Authorization','Bearer '||secret),body=>'{}'::jsonb,timeout_milliseconds=>60000);
end $$;
revoke all on function public.cloud_tick() from public,anon,authenticated,service_role;
