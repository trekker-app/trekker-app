-- Trekker step 9: places in their own table (one row per place) instead of one big published file.
-- Paste all of this into Supabase → SQL Editor → New query → Run. Safe to run more than once.

create table if not exists public.places (
  id         text primary key,
  data       jsonb not null,
  o          integer not null default 0,      -- display order (same order as before)
  h          text,                            -- short fingerprint, so the admin uploads only changed places
  del        boolean not null default false,  -- removed from the app (kept so phones learn about it)
  updated_at timestamptz not null default clock_timestamp()
);
create index if not exists places_updated_at on public.places (updated_at);

-- every change gets a fresh time, so the app can download only what changed since its last visit
create or replace function public.tk_places_touch() returns trigger
language plpgsql as $$ begin new.updated_at := clock_timestamp(); return new; end $$;
drop trigger if exists places_touch on public.places;
create trigger places_touch before insert or update on public.places
  for each row execute function public.tk_places_touch();

alter table public.places enable row level security;
drop policy if exists "everyone reads places" on public.places;
create policy "everyone reads places" on public.places for select using (true);
drop policy if exists "admin inserts places" on public.places;
create policy "admin inserts places" on public.places for insert with check (public.tk_is_admin());
drop policy if exists "admin updates places" on public.places;
create policy "admin updates places" on public.places for update using (public.tk_is_admin()) with check (public.tk_is_admin());
drop policy if exists "admin deletes places" on public.places;
create policy "admin deletes places" on public.places for delete using (public.tk_is_admin());

grant select on public.places to anon, authenticated;
grant insert, update, delete on public.places to authenticated;
