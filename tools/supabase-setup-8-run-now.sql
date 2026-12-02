-- Trekker Links: «حلّل الحين» button (Ahmed 2026-12-02).
-- The app asks for a run; an hourly check task sees the request, analyses Ahmed's new links and marks it served.
-- Run once in Supabase → SQL Editor (after supabase-setup-7-links.sql). No secrets in this file.

create table if not exists public.tk_run (
  id int primary key default 1 check (id = 1),
  asked timestamptz,
  served timestamptz
);
alter table public.tk_run enable row level security;   -- no policies: only the functions below
insert into public.tk_run (id) values (1) on conflict do nothing;

create or replace function public.tk_run_ask(k text) returns json
language plpgsql security definer set search_path = public as $$
declare r tk_run;
begin
  if not tk_links_ok(k) then raise exception 'bad key'; end if;
  update tk_run set asked = now() where id = 1 returning * into r;
  return json_build_object('asked', r.asked, 'served', r.served);
end $$;

create or replace function public.tk_run_state(k text) returns json
language plpgsql stable security definer set search_path = public as $$
declare r tk_run;
begin
  if not tk_links_ok(k) then raise exception 'bad key'; end if;
  select * into r from tk_run where id = 1;
  return json_build_object('asked', r.asked, 'served', r.served,
    'pending', r.asked is not null and (r.served is null or r.asked > r.served));
end $$;

create or replace function public.tk_run_done(k text) returns void
language plpgsql security definer set search_path = public as $$
begin
  if not tk_links_ok(k) then raise exception 'bad key'; end if;
  update tk_run set served = now() where id = 1;
end $$;

grant execute on function public.tk_run_ask(text) to anon, authenticated;
grant execute on function public.tk_run_state(text) to anon, authenticated;
grant execute on function public.tk_run_done(text) to anon, authenticated;
