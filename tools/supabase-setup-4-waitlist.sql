-- Trekker: waitlist for the pre-launch page (gotrekker.app/join).
-- Paste all of this into Supabase → SQL Editor → New query → Run. Safe to run again.

create table if not exists public.waitlist (
  id         bigserial primary key,
  created_at timestamptz not null default now(),
  name       text,
  contact    text not null unique,      -- WhatsApp number (digits, with country code) or email (lower case)
  country    text,
  lang       text,
  code       text not null unique,      -- this person's own invite code
  ref        text                       -- the invite code that brought them, if any
);
alter table public.waitlist enable row level security;

-- Nobody reads the list directly except the admin account. Visitors only go through the two functions below.
drop policy if exists "admin reads waitlist" on public.waitlist;
create policy "admin reads waitlist" on public.waitlist for select using (public.tk_is_admin());
drop policy if exists "admin deletes waitlist" on public.waitlist;
create policy "admin deletes waitlist" on public.waitlist for delete using (public.tk_is_admin());
grant select, delete on public.waitlist to authenticated;

-- Join (or look up an existing sign-up). Returns this person's code, place in line and how many friends they invited.
create or replace function public.tk_waitlist_join(p_name text, p_contact text, p_country text, p_ref text, p_lang text)
returns json language plpgsql security definer set search_path = '' as $$
declare
  c text := lower(trim(coalesce(p_contact, '')));
  r public.waitlist;
  new_code text;
begin
  if c ~ '^[+0-9 ()-]+$' then
    c := regexp_replace(c, '[^0-9]', '', 'g');
    if length(c) < 8 or length(c) > 15 then raise exception 'bad_contact'; end if;
  elsif c !~ '^[^@\s]+@[^@\s]+\.[a-z]{2,}$' or length(c) > 120 then
    raise exception 'bad_contact';
  end if;

  select * into r from public.waitlist w where w.contact = c;
  if not found then
    loop
      new_code := upper(substr(md5(random()::text || clock_timestamp()::text), 1, 6));
      exit when not exists (select 1 from public.waitlist w where w.code = new_code);
    end loop;
    insert into public.waitlist (name, contact, country, lang, code, ref)
    values (left(nullif(trim(p_name), ''), 60), c, left(p_country, 40), left(p_lang, 5), new_code,
            (select w.code from public.waitlist w where w.code = upper(left(trim(coalesce(p_ref, '')), 12))))
    returning * into r;
  end if;

  return json_build_object(
    'code', r.code,
    'position', (select count(*) from public.waitlist w where w.id <= r.id),
    'invited', (select count(*) from public.waitlist w where w.ref = r.code));
end $$;

-- Stats for someone who already joined (by their own code).
create or replace function public.tk_waitlist_stats(p_code text)
returns json language sql stable security definer set search_path = '' as $$
  select json_build_object(
    'code', r.code,
    'position', (select count(*) from public.waitlist w where w.id <= r.id),
    'invited', (select count(*) from public.waitlist w where w.ref = r.code),
    'total', (select count(*) from public.waitlist))
  from public.waitlist r where r.code = upper(trim(p_code))
$$;

revoke all on function public.tk_waitlist_join(text, text, text, text, text) from public;
revoke all on function public.tk_waitlist_stats(text) from public;
grant execute on function public.tk_waitlist_join(text, text, text, text, text) to anon, authenticated;
grant execute on function public.tk_waitlist_stats(text) to anon, authenticated;
