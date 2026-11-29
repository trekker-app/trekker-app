-- Trekker: one-time database setup. Paste all of this into Supabase → SQL Editor → New query → Run.

-- 1) One table for everything the admin saves. Rows under "pub/" are what the app reads.
create table if not exists public.docs (
  path       text primary key,
  coll       text not null default '',
  data       jsonb,
  updated_at timestamptz not null default now()
);
alter table public.docs enable row level security;

-- 2) Only the admin account can read private rows or change anything.
create or replace function public.tk_is_admin() returns boolean
language sql stable as $$
  select lower(coalesce(auth.jwt() ->> 'email', '')) = 'trekker.appkwt@gmail.com'
$$;

drop policy if exists "read published or admin" on public.docs;
create policy "read published or admin" on public.docs
  for select using (path like 'pub/%' or public.tk_is_admin());
drop policy if exists "admin inserts" on public.docs;
create policy "admin inserts" on public.docs
  for insert with check (public.tk_is_admin());
drop policy if exists "admin updates" on public.docs;
create policy "admin updates" on public.docs
  for update using (public.tk_is_admin()) with check (public.tk_is_admin());
drop policy if exists "admin deletes" on public.docs;
create policy "admin deletes" on public.docs
  for delete using (public.tk_is_admin());

-- 3) Live updates between your devices.
do $$ begin
  alter publication supabase_realtime add table public.docs;
exception when duplicate_object then null; end $$;

-- 4) Photos: public to view, only the admin can upload or delete.
insert into storage.buckets (id, name, public) values ('assets', 'assets', true)
  on conflict (id) do update set public = true;
drop policy if exists "admin uploads" on storage.objects;
create policy "admin uploads" on storage.objects
  for insert with check (bucket_id = 'assets' and public.tk_is_admin());
drop policy if exists "admin updates files" on storage.objects;
create policy "admin updates files" on storage.objects
  for update using (bucket_id = 'assets' and public.tk_is_admin());
drop policy if exists "admin deletes files" on storage.objects;
create policy "admin deletes files" on storage.objects
  for delete using (bucket_id = 'assets' and public.tk_is_admin());
