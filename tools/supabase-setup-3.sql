-- Trekker: make the database itself require the authenticator code once two-step verification is turned on.
-- Paste into Supabase → SQL Editor → New query → Run (after turning on two-step verification in the admin).
create or replace function public.tk_is_admin() returns boolean
language sql stable security definer set search_path = '' as $$
  select lower(coalesce(auth.jwt() ->> 'email', '')) = 'trekker.appkwt@gmail.com'
     and (
       coalesce(auth.jwt() ->> 'aal', '') = 'aal2'
       or not exists (select 1 from auth.mfa_factors f where f.user_id = auth.uid() and f.status = 'verified')
     )
$$;
grant execute on function public.tk_is_admin() to anon, authenticated;
