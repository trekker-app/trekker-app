-- Trekker: «حذف الحساب» inside the app (Google Play requires in-app account deletion). 2026-12-10
-- Paste all of this into Supabase → SQL Editor → New query → Run. Safe to run again.
--
-- The signed-in user calls rpc tk_delete_me with their own login token. It deletes:
--   * their login (auth.users; Supabase removes their identities and sessions with it),
--   * their AI question counter (ai_usage rows keyed by their user id),
--   * their waitlist row, if they joined it with the same email.
-- Everything else about a user (saved places, outings, ratings, comments) lives only on their phone,
-- and the app wipes it right after this call succeeds.
-- The admin account can never be deleted this way. The Google Play reviewer account keeps its login
-- (so the next reviewer can still sign in) but loses all its data the same way.

create or replace function public.tk_delete_me() returns text
language plpgsql security definer set search_path = '' as $$
declare uid uuid := auth.uid(); em text := lower(coalesce(auth.jwt() ->> 'email', ''));
begin
  if uid is null then raise exception 'not signed in'; end if;
  if em = 'trekker.appkwt@gmail.com' then raise exception 'the admin account cannot be deleted from the app'; end if;
  if to_regclass('public.ai_usage') is not null then
    execute 'delete from public.ai_usage where dev = $1' using uid::text;
  end if;
  if em <> '' and to_regclass('public.waitlist') is not null then
    execute 'delete from public.waitlist where lower(contact) = $1' using em;
  end if;
  if em = 'review@gotrekker.app' then
    update auth.users set raw_user_meta_data = '{}'::jsonb where id = uid;
    return 'reviewer data cleared';
  end if;
  delete from auth.users where id = uid;
  return 'deleted';
end $$;
revoke all on function public.tk_delete_me() from public, anon;
grant execute on function public.tk_delete_me() to authenticated;
