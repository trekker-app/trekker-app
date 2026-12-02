-- Trekker Links (2026-12-02): Ahmed's private share-menu app sends TikTok / Instagram links here.
-- The Trend Scout reads the new ones first. Only the admin (and holders of the private link key) can read them.
create table if not exists public.trend_links (
  id bigint generated always as identity primary key,
  url text not null unique,
  country text,
  note text,
  status text not null default 'new',   -- new | review | exists | unclear | trend
  place text,
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now()
);
alter table public.trend_links enable row level security;
drop policy if exists "admin all" on public.trend_links;
create policy "admin all" on public.trend_links for all using (public.tk_is_admin()) with check (public.tk_is_admin());

-- private settings: no policies, so nobody reads it through the API; only the functions below.
create table if not exists public.tk_secret (name text primary key, val text not null);
alter table public.tk_secret enable row level security;

create or replace function public.tk_links_ok(k text) returns boolean
language sql stable security definer set search_path = public as $$
  select exists (select 1 from tk_secret where name = 'links_key'
                 and val = lower(replace(coalesce(k, ''), '-', '')))
$$;
revoke all on function public.tk_links_ok(text) from public, anon, authenticated;

create or replace function public.tk_link_add(k text, u text, c text default null, n text default null)
returns json language plpgsql security definer set search_path = public as $$
declare r trend_links;
begin
  if not tk_links_ok(k) then raise exception 'bad key'; end if;
  u := btrim(u);
  if u !~ '^https?://' or length(u) > 600 then raise exception 'bad url'; end if;
  insert into trend_links (url, country, note)
  values (u, nullif(left(btrim(c), 60), ''), nullif(left(btrim(n), 300), ''))
  on conflict (url) do update set
    country = coalesce(excluded.country, trend_links.country),
    note = coalesce(excluded.note, trend_links.note), updated_at = now()
  returning * into r;
  return json_build_object('id', r.id, 'status', r.status, 'again', r.created_at < now() - interval '2 seconds');
end $$;

create or replace function public.tk_link_list(k text, only_new boolean default false)
returns setof public.trend_links language plpgsql stable security definer set search_path = public as $$
begin
  if not tk_links_ok(k) then raise exception 'bad key'; end if;
  return query select * from trend_links where (not only_new or status = 'new')
    order by created_at desc limit 300;
end $$;

create or replace function public.tk_link_mark(k text, link_id bigint, st text, pl text default null)
returns void language plpgsql security definer set search_path = public as $$
begin
  if not tk_links_ok(k) then raise exception 'bad key'; end if;
  if st not in ('new', 'review', 'exists', 'unclear', 'trend') then raise exception 'bad status'; end if;
  update trend_links set status = st, place = coalesce(nullif(left(btrim(pl), 120), ''), place), updated_at = now()
  where id = link_id;
end $$;

create or replace function public.tk_link_del(k text, link_id bigint)
returns void language plpgsql security definer set search_path = public as $$
begin
  if not tk_links_ok(k) then raise exception 'bad key'; end if;
  delete from trend_links where id = link_id;
end $$;

-- the admin (signed in) can see the key once to type it into the Trekker Links app
create or replace function public.tk_links_key() returns text
language sql stable security definer set search_path = public as $$
  select case when tk_is_admin() then (select val from tk_secret where name = 'links_key') end
$$;
grant execute on function public.tk_links_key() to authenticated;

grant execute on function public.tk_link_add(text, text, text, text) to anon, authenticated;
grant execute on function public.tk_link_list(text, boolean) to anon, authenticated;
grant execute on function public.tk_link_mark(text, bigint, text, text) to anon, authenticated;
grant execute on function public.tk_link_del(text, bigint) to anon, authenticated;
grant select, insert, update, delete on public.trend_links to authenticated;
-- The private link key is set in a separate step that is NOT kept in this public repository.


-- ===== 2026-12-02 b: the video itself (Trekker Links downloads it on Ahmed's phone and uploads it here) =====
alter table public.trend_links add column if not exists media text[] not null default '{}';  -- storage paths
alter table public.trend_links add column if not exists media_st text not null default 'none'; -- none | ok | fail
alter table public.trend_links add column if not exists places int;                            -- how many places the scout found
alter table public.trend_links alter column url drop not null;  -- shared files from the gallery have no link

-- a key check the storage rules can use (same strength as tk_link_add)
create or replace function public.tk_media_ok(k text) returns boolean
language sql stable security definer set search_path = public as $$ select tk_links_ok(k) $$;
grant execute on function public.tk_media_ok(text) to anon, authenticated;

insert into storage.buckets (id, name, public, file_size_limit)
values ('trend-media', 'trend-media', false, 52428800)
on conflict (id) do update set public = false, file_size_limit = 52428800;

-- files live under <link key>/... : only holders of the key (Ahmed's app, the Trend Scout) can add, read or delete them
drop policy if exists "trend media add" on storage.objects;
create policy "trend media add" on storage.objects for insert to anon, authenticated
  with check (bucket_id = 'trend-media' and public.tk_media_ok((storage.foldername(name))[1]));
drop policy if exists "trend media read" on storage.objects;
create policy "trend media read" on storage.objects for select to anon, authenticated
  using (bucket_id = 'trend-media' and (public.tk_media_ok((storage.foldername(name))[1]) or public.tk_is_admin()));
drop policy if exists "trend media delete" on storage.objects;
create policy "trend media delete" on storage.objects for delete to anon, authenticated
  using (bucket_id = 'trend-media' and (public.tk_media_ok((storage.foldername(name))[1]) or public.tk_is_admin()));

-- add a link and/or files; returns the row id
create or replace function public.tk_link_add2(k text, u text default null, c text default null, n text default null)
returns json language plpgsql security definer set search_path = public as $$
declare r trend_links;
begin
  if not tk_links_ok(k) then raise exception 'bad key'; end if;
  u := nullif(btrim(coalesce(u, '')), '');
  if u is not null and (u !~ '^https?://' or length(u) > 600) then raise exception 'bad url'; end if;
  if u is null then
    insert into trend_links (url, country, note) values (null, nullif(left(btrim(c), 60), ''), nullif(left(btrim(n), 300), '')) returning * into r;
  else
    insert into trend_links (url, country, note)
    values (u, nullif(left(btrim(c), 60), ''), nullif(left(btrim(n), 300), ''))
    on conflict (url) do update set country = coalesce(excluded.country, trend_links.country),
      note = coalesce(excluded.note, trend_links.note), updated_at = now()
    returning * into r;
  end if;
  return json_build_object('id', r.id, 'status', r.status, 'again', r.created_at < now() - interval '2 seconds');
end $$;
grant execute on function public.tk_link_add2(text, text, text, text) to anon, authenticated;

-- the app reports the uploaded files (or a failed download); the scout clears them after analysis
create or replace function public.tk_link_media(k text, link_id bigint, paths text[], st text, cap text default null)
returns void language plpgsql security definer set search_path = public as $$
begin
  if not tk_links_ok(k) then raise exception 'bad key'; end if;
  if st not in ('none', 'ok', 'fail') then raise exception 'bad status'; end if;
  update trend_links set media = coalesce(paths, '{}'), media_st = st, updated_at = now(),
    note = case when nullif(btrim(cap), '') is null then note
                else left(coalesce(note || ' | ', '') || 'Caption: ' || btrim(cap), 1500) end
  where id = link_id;
end $$;
grant execute on function public.tk_link_media(text, bigint, text[], text, text) to anon, authenticated;

create or replace function public.tk_link_mark2(k text, link_id bigint, st text, pl text default null, cnt int default null)
returns void language plpgsql security definer set search_path = public as $$
begin
  perform tk_link_mark(k, link_id, st, pl);
  if cnt is not null then update trend_links set places = cnt where id = link_id; end if;
end $$;
grant execute on function public.tk_link_mark2(text, bigint, text, text, int) to anon, authenticated;
