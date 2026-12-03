-- Trekker step 10: the admin's review list and approved/rejected places in their own table (one row per place),
-- so approving a place sends one small row instead of the whole list. Admin only: the app never reads it.
-- Paste all of this into Supabase → SQL Editor → New query → Run. Safe to run more than once.

create table if not exists public.review_rows (
  k          text not null,                  -- imp = waiting for review, ok = approved, no = rejected, rx = other review settings
  id         text not null,
  v          jsonb,
  h          text,                           -- short fingerprint, so only changed rows are uploaded
  o          double precision not null default 0,  -- order of the review list
  del        boolean not null default false, -- removed (kept so the other devices learn about it)
  updated_at timestamptz not null default clock_timestamp(),
  primary key (k, id)
);
create index if not exists review_rows_updated_at on public.review_rows (updated_at);

create or replace function public.tk_review_touch() returns trigger
language plpgsql as $$ begin new.updated_at := clock_timestamp(); return new; end $$;
drop trigger if exists review_rows_touch on public.review_rows;
create trigger review_rows_touch before insert or update on public.review_rows
  for each row execute function public.tk_review_touch();

alter table public.review_rows enable row level security;
drop policy if exists "admin reads review" on public.review_rows;
create policy "admin reads review" on public.review_rows for select using (public.tk_is_admin());
drop policy if exists "admin inserts review" on public.review_rows;
create policy "admin inserts review" on public.review_rows for insert with check (public.tk_is_admin());
drop policy if exists "admin updates review" on public.review_rows;
create policy "admin updates review" on public.review_rows for update using (public.tk_is_admin()) with check (public.tk_is_admin());
drop policy if exists "admin deletes review" on public.review_rows;
create policy "admin deletes review" on public.review_rows for delete using (public.tk_is_admin());

revoke all on public.review_rows from anon;
grant select, insert, update, delete on public.review_rows to authenticated;
