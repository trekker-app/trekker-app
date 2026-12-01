-- Trekker «اسأل Trekker» (AI assistant, Gulf accounts only) — daily question limit per device.
-- Run once in Supabase → SQL Editor. Only the Edge Function "ask" (service_role) can call tk_ai_take.

create table if not exists public.ai_usage (
  dev  text not null,
  day  date not null default (now() at time zone 'Asia/Kuwait')::date,
  n    int  not null default 0,
  primary key (dev, day)
);
alter table public.ai_usage enable row level security;   -- no policies: nobody but service_role reads or writes it

-- Takes one question from today's allowance. Returns how many are left after this one, or -1 if none were left.
create or replace function public.tk_ai_take(p_dev text, p_cap int)
returns int language plpgsql security definer set search_path = public as $$
declare v int;
begin
  insert into ai_usage(dev, day, n) values (p_dev, (now() at time zone 'Asia/Kuwait')::date, 1)
  on conflict (dev, day) do update set n = ai_usage.n + 1
  where ai_usage.n < p_cap
  returning n into v;
  if v is null then return -1; end if;
  return p_cap - v;
end $$;

revoke all on function public.tk_ai_take(text, int) from public, anon, authenticated;
grant execute on function public.tk_ai_take(text, int) to service_role;
grant all on public.ai_usage to service_role;
