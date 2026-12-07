-- Trekker: limits so nobody can flood the public parts (waitlist, app events) with spam.
-- Paste all of this into Supabase → SQL Editor → New query → Run. Safe to run again.

create table if not exists public.tk_rate (
  bucket text not null,
  who    text not null,
  at     timestamptz not null default now()
);
create index if not exists tk_rate_idx on public.tk_rate (bucket, who, at);
alter table public.tk_rate enable row level security;   -- no policies: only the function below touches it

-- The caller's IP address as Supabase passes it on (falls back to 'unknown').
create or replace function public.tk_ip() returns text
language sql stable set search_path = '' as $$
  select coalesce(
    nullif(split_part(coalesce(current_setting('request.headers', true)::json ->> 'x-forwarded-for', ''), ',', 1), ''),
    current_setting('request.headers', true)::json ->> 'cf-connecting-ip',
    'unknown')
$$;

-- Records one hit and returns false when this IP (or everyone together) is over the limit.
create or replace function public.tk_rate_hit(p_bucket text, p_per_ip int, p_all int, p_window interval)
returns boolean language plpgsql security definer set search_path = '' as $$
declare ip text := public.tk_ip(); n_ip int; n_all int;
begin
  if random() < 0.02 then delete from public.tk_rate where at < now() - interval '2 days'; end if;
  select count(*) into n_ip from public.tk_rate where bucket = p_bucket and who = ip and at > now() - p_window;
  select count(*) into n_all from public.tk_rate where bucket = p_bucket and at > now() - p_window;
  if n_ip >= p_per_ip or n_all >= p_all then return false; end if;
  insert into public.tk_rate (bucket, who) values (p_bucket, ip);
  return true;
end $$;
revoke all on function public.tk_rate_hit(text, int, int, interval) from public, anon, authenticated;

-- Waitlist: at most 10 sign-ups/look-ups per hour from one IP, and 1,000 per hour in total.
create or replace function public.tk_waitlist_join(p_name text, p_contact text, p_country text, p_ref text, p_lang text)
returns json language plpgsql security definer set search_path = '' as $$
declare
  c text := lower(trim(coalesce(p_contact, '')));
  r public.waitlist;
  new_code text;
begin
  if not public.tk_rate_hit('waitlist', 10, 1000, interval '1 hour') then raise exception 'rate_limited'; end if;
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
revoke all on function public.tk_waitlist_join(text, text, text, text, text) from public;
grant execute on function public.tk_waitlist_join(text, text, text, text, text) to anon, authenticated;

-- App events (opens, «go», shares): at most 300 per hour from one IP and 50,000 per hour in total.
-- Over the limit the event is silently dropped, so the app never shows an error.
create or replace function public.tk_events_limit() returns trigger
language plpgsql security definer set search_path = '' as $$
begin
  if not public.tk_rate_hit('events', 300, 50000, interval '1 hour') then return null; end if;
  return new;
end $$;
drop trigger if exists tk_events_limit on public.events;
create trigger tk_events_limit before insert on public.events for each row execute function public.tk_events_limit();
