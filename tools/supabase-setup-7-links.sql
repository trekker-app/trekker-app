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
