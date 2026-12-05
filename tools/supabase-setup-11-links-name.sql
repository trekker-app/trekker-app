-- Trekker Links: Ahmed types the place name for a link the scout could not identify («ما انعرف المكان»).
-- The link goes back to «بالانتظار» with the name; the next run searches it on Google Maps / OpenStreetMap.
-- No key in this file (the function checks the app's link code like the others). Run once in Supabase → SQL Editor.
create or replace function public.tk_link_name(k text, link_id bigint, n text)
returns void language plpgsql security definer set search_path = public as $$
begin
  if not tk_links_ok(k) then raise exception 'bad key'; end if;
  n := nullif(left(btrim(coalesce(n, '')), 200), '');
  if n is null then raise exception 'empty name'; end if;
  update trend_links set status = 'new', places = null, updated_at = now(),
    note = left('NAME FROM AHMED: ' || n || coalesce(' | ' || note, ''), 1500)
  where id = link_id;
end $$;
grant execute on function public.tk_link_name(text, bigint, text) to anon, authenticated;
