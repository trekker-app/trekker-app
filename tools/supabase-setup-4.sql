-- Trekker step 4: safety net + usage numbers. Paste all of this into Supabase → SQL Editor → New query → Run.
-- Safe to run more than once.

-- 0) The nightly backup reads with the Supabase secret key (role service_role), which needs read access too.
grant select on public.docs to service_role;
-- 2026-12-12: the backup also saves these tables (tools/backup.py TABLES)
grant select on public.places, public.review_rows, public.waitlist, public.trend_links, public.events to service_role;

-- 1) History of every admin document: before a row in "docs" is changed or deleted, its old copy is kept.
--    At most one copy per document per hour, kept for 3 days (so the free 500 MB database never fills up).
create table if not exists public.docs_history (
  id         bigserial primary key,
  path       text not null,
  data       jsonb,
  changed_at timestamptz not null default now(),
  op         text not null
);
create index if not exists docs_history_path_time on public.docs_history (path, changed_at desc);
alter table public.docs_history enable row level security;
drop policy if exists "admin reads history" on public.docs_history;
create policy "admin reads history" on public.docs_history for select using (public.tk_is_admin());
revoke all on public.docs_history from anon;
grant select on public.docs_history to authenticated;

create or replace function public.tk_keep_history() returns trigger
language plpgsql security definer set search_path = '' as $$
begin
  if tg_op = 'DELETE' or not exists (
       select 1 from public.docs_history h
       where h.path = old.path and h.changed_at > now() - interval '1 hour') then
    insert into public.docs_history (path, data, op) values (old.path, old.data, lower(tg_op));
  end if;
  delete from public.docs_history where changed_at < now() - interval '3 days';
  return null;
end $$;
drop trigger if exists docs_keep_history on public.docs;
create trigger docs_keep_history after update or delete on public.docs
  for each row execute function public.tk_keep_history();

-- Put a document back the way it was at a given time (admin only). Example:
--   select public.tk_restore('pub/app', '2026-12-01 07:00+03');
create or replace function public.tk_restore(p text, at timestamptz) returns text
language plpgsql security definer set search_path = '' as $$
declare h record;
begin
  if not public.tk_is_admin() and current_user not in ('postgres', 'service_role') then
    raise exception 'admin only';
  end if;
  select * into h from public.docs_history
   where path = p and changed_at <= at order by changed_at desc limit 1;
  if not found then return 'no saved copy of ' || p || ' before ' || at; end if;
  insert into public.docs (path, coll, data, updated_at)
  values (p, regexp_replace(p, '/[^/]*$', ''), h.data, now())
  on conflict (path) do update set data = excluded.data, updated_at = now();
  return 'restored ' || p || ' to the copy saved at ' || h.changed_at;
end $$;
revoke all on function public.tk_restore(text, timestamptz) from anon;
grant execute on function public.tk_restore(text, timestamptz) to authenticated;

-- 2) Usage numbers from the app: which places people open and how often they press «ذهاب للموقع».
--    Anyone can add a row (no personal data: place id, what happened, country of the app, a random device id);
--    only the admin can read them.
create table if not exists public.events (
  id     bigserial primary key,
  at     timestamptz not null default now(),
  ev     text not null check (ev in ('open', 'go', 'share', 'call', 'site')),
  pid    text not null check (length(pid) <= 80),
  dev    text check (length(dev) <= 40),
  cc     text check (length(cc) <= 4),
  lang   text check (length(lang) <= 5)
);
create index if not exists events_pid on public.events (pid, ev);
create index if not exists events_at on public.events (at desc);
alter table public.events enable row level security;
drop policy if exists "anyone adds events" on public.events;
create policy "anyone adds events" on public.events for insert with check (true);
drop policy if exists "admin reads events" on public.events;
create policy "admin reads events" on public.events for select using (public.tk_is_admin());
grant insert on public.events to anon, authenticated;
grant usage, select on sequence public.events_id_seq to anon, authenticated;
grant select on public.events to authenticated;

-- Totals per place for the admin (open / go counts, all time and last 30 days).
create or replace view public.event_totals with (security_invoker = true) as
  select pid,
         count(*) filter (where ev = 'open')                                       as opens,
         count(*) filter (where ev = 'go')                                         as gos,
         count(*) filter (where ev = 'open' and at > now() - interval '30 days')   as opens_30d,
         count(*) filter (where ev = 'go'   and at > now() - interval '30 days')   as gos_30d,
         max(at)                                                                    as last_at
  from public.events group by pid;
grant select on public.event_totals to authenticated;
