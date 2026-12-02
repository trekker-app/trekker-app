-- Trekker «ترند تلقائي»: most visited places in the last N days (opens + 3 × «ودني له»).
-- Run once in Supabase → SQL Editor. Safe to run again.
-- The app reads only place ids and a score (no devices, no users).
create or replace function public.tk_hot(p_days int default 7, p_lim int default 20, p_min int default 5)
returns table (pid text, score bigint)
language sql stable security definer set search_path = public as $$
  select e.pid,
         count(*) filter (where e.ev = 'open') + 3 * count(*) filter (where e.ev = 'go') as score
  from public.events e
  where e.at > now() - make_interval(days => least(greatest(p_days, 1), 30))
  group by e.pid
  having count(*) filter (where e.ev = 'open') + 3 * count(*) filter (where e.ev = 'go') >= greatest(p_min, 1)
  order by score desc
  limit least(greatest(p_lim, 1), 50);
$$;
revoke all on function public.tk_hot(int, int, int) from public;
grant execute on function public.tk_hot(int, int, int) to anon, authenticated;
