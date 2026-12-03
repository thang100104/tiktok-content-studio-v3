-- Run AFTER configuring studio_worker_url and studio_worker_secret in Vault.
-- Check: select name from vault.secrets; (Do not select decrypted values.)
do $$ begin
 if not exists(select 1 from vault.secrets where name='studio_worker_url')
 or not exists(select 1 from vault.secrets where name='studio_worker_secret') then
  raise exception 'Hãy thêm hai secret vào Supabase Vault trước';
 end if;
end $$;
select cron.schedule('studio-production-5m','*/5 * * * *','select public.cloud_tick();');
-- Stop: select cron.unschedule('studio-production-5m');
