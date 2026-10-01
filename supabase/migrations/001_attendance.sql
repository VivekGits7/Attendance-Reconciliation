begin;

-- Membership is provisioned by an administrator, never by the browser.
create table public.attendance_members (
  user_id uuid primary key references auth.users(id)
);
alter table public.attendance_members enable row level security;
grant select on public.attendance_members to authenticated;
create policy "Read own membership" on public.attendance_members
  for select to authenticated using (user_id = auth.uid());

-- ponytail: immutable JSON snapshots for small spreadsheet batches; normalize rows when cross-batch reporting is needed.
create table public.attendance_batches (
  id uuid primary key default gen_random_uuid(),
  label text not null check (length(label) between 1 and 200),
  dataset jsonb not null check (
    jsonb_typeof(dataset) = 'object' and dataset ?& array['roster', 'punches', 'start', 'end'] and
    jsonb_typeof(dataset->'roster') = 'array' and
    jsonb_typeof(dataset->'punches') = 'array' and
    dataset ? 'start' and dataset ? 'end'
  ),
  created_by uuid not null default auth.uid() references auth.users(id),
  created_at timestamptz not null default now()
);
alter table public.attendance_batches enable row level security;
grant select, insert on public.attendance_batches to authenticated;
create policy "Members read batches" on public.attendance_batches for select to authenticated
  using (exists (select 1 from public.attendance_members where user_id = auth.uid()));
create policy "Members create batches" on public.attendance_batches for insert to authenticated
  with check (created_by = auth.uid() and exists (select 1 from public.attendance_members where user_id = auth.uid()));

create table public.attendance_reviews (
  batch_id uuid not null references public.attendance_batches(id),
  employee_code text not null,
  reviewed boolean not null,
  note text not null default '' check (length(note) <= 2000),
  reviewed_by uuid not null default auth.uid() references auth.users(id),
  updated_at timestamptz not null default now(),
  primary key (batch_id, employee_code)
);
alter table public.attendance_reviews enable row level security;
grant select, insert, update on public.attendance_reviews to authenticated;
create policy "Members read reviews" on public.attendance_reviews for select to authenticated
  using (exists (select 1 from public.attendance_members where user_id = auth.uid()));
create policy "Members create reviews" on public.attendance_reviews for insert to authenticated
  with check (reviewed_by = auth.uid() and exists (select 1 from public.attendance_members where user_id = auth.uid()));
create policy "Members update reviews" on public.attendance_reviews for update to authenticated
  using (exists (select 1 from public.attendance_members where user_id = auth.uid()))
  with check (reviewed_by = auth.uid() and exists (select 1 from public.attendance_members where user_id = auth.uid()));

create table public.attendance_audit (
  id bigint generated always as identity primary key,
  batch_id uuid not null references public.attendance_batches(id),
  actor uuid not null references auth.users(id),
  action text not null,
  employee_code text,
  details jsonb not null,
  created_at timestamptz not null default now()
);
alter table public.attendance_audit enable row level security;
grant select on public.attendance_audit to authenticated;
create policy "Members read audit" on public.attendance_audit for select to authenticated
  using (exists (select 1 from public.attendance_members where user_id = auth.uid()));

create function public.audit_attendance() returns trigger
language plpgsql security definer set search_path = '' as $$
begin
  if TG_TABLE_NAME = 'attendance_reviews' then
    if not exists (
      select 1 from public.attendance_batches b,
      jsonb_array_elements(b.dataset->'roster') employee
      where b.id = new.batch_id and employee->>'code' = new.employee_code
    ) then raise exception 'Employee does not belong to this batch'; end if;
    new.reviewed_by := auth.uid();
    new.updated_at := now();
    insert into public.attendance_audit(batch_id, actor, action, employee_code, details)
    values (new.batch_id, auth.uid(), 'review_' || lower(TG_OP), new.employee_code,
      jsonb_build_object('before', case when TG_OP = 'UPDATE' then to_jsonb(old) else null end, 'after', to_jsonb(new)));
  else
    insert into public.attendance_audit(batch_id, actor, action, details)
    values (new.id, auth.uid(), 'batch_created', jsonb_build_object('label', new.label));
  end if;
  return new;
end;
$$;
revoke all on function public.audit_attendance() from public;
create trigger audit_batch after insert on public.attendance_batches for each row execute function public.audit_attendance();
create trigger audit_review before insert or update on public.attendance_reviews for each row execute function public.audit_attendance();
commit;
