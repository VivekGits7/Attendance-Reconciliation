begin;

create table public.attendance_rosters (
  id bigint generated always as identity primary key,
  effective_from date not null,
  file_hash text not null check (file_hash ~ '^[a-f0-9]{64}$'),
  filename text not null check (length(filename) between 1 and 200),
  rows jsonb not null check (jsonb_typeof(rows) = 'array' and jsonb_array_length(rows) between 1 and 20000),
  created_by uuid not null default auth.uid() references auth.users(id),
  created_at timestamptz not null default now(),
  unique (effective_from, file_hash)
);
alter table public.attendance_rosters enable row level security;
grant select on public.attendance_rosters to authenticated;
create policy "Members read rosters" on public.attendance_rosters for select to authenticated
  using (exists (select 1 from public.attendance_members where user_id = auth.uid()));

create table public.attendance_imports (
  id uuid primary key default gen_random_uuid(),
  file_hash text not null unique check (file_hash ~ '^[a-f0-9]{64}$'),
  filename text not null check (length(filename) between 1 and 200),
  added integer not null,
  skipped integer not null,
  created_by uuid not null default auth.uid() references auth.users(id),
  created_at timestamptz not null default now()
);
alter table public.attendance_imports enable row level security;
grant select on public.attendance_imports to authenticated;
create policy "Members read imports" on public.attendance_imports for select to authenticated
  using (exists (select 1 from public.attendance_members where user_id = auth.uid()));

create table public.attendance_punches (
  employee_code text not null check (length(employee_code) between 1 and 100),
  attendance_date date not null,
  first_punch timestamp without time zone not null,
  last_punch timestamp without time zone not null,
  import_id uuid not null references public.attendance_imports(id),
  primary key (employee_code, attendance_date),
  check (last_punch >= first_punch and first_punch::date = attendance_date)
);
create index attendance_punches_date on public.attendance_punches(attendance_date, employee_code);
alter table public.attendance_punches enable row level security;
grant select on public.attendance_punches to authenticated;
create policy "Members read punches" on public.attendance_punches for select to authenticated
  using (exists (select 1 from public.attendance_members where user_id = auth.uid()));

create table public.attendance_import_audit (
  id bigint generated always as identity primary key,
  actor uuid not null references auth.users(id),
  action text not null,
  details jsonb not null,
  created_at timestamptz not null default now()
);
alter table public.attendance_import_audit enable row level security;
grant select on public.attendance_import_audit to authenticated;
create policy "Members read import audit" on public.attendance_import_audit for select to authenticated
  using (exists (select 1 from public.attendance_members where user_id = auth.uid()));

-- Browser writes go through these transactional functions, not direct table writes.
create function public.save_attendance_roster(p_effective date, p_hash text, p_filename text, p_rows jsonb)
returns jsonb language plpgsql security definer set search_path = '' as $$
declare roster_id bigint;
begin
  if not exists (select 1 from public.attendance_members where user_id = auth.uid()) then
    raise exception 'HR membership is required';
  end if;
  if p_effective is null or p_rows is null or jsonb_typeof(p_rows) <> 'array' or jsonb_array_length(p_rows) not between 1 and 20000 then
    raise exception 'A valid roster and effective date are required';
  end if;
  if exists (select 1 from jsonb_array_elements(p_rows) r where
    jsonb_typeof(r) <> 'object' or not (r ?& array['code','name','base','office','weekdays'])
    or jsonb_typeof(r->'code') <> 'string' or length(r->>'code') not between 1 and 100
    or jsonb_typeof(r->'name') <> 'string' or length(r->>'name') = 0
    or jsonb_typeof(r->'weekdays') <> 'array') then raise exception 'Invalid roster row'; end if;
  if exists (select 1 from jsonb_array_elements(p_rows) r where jsonb_array_length(r->'weekdays') <> 5)
    or exists (select 1 from jsonb_array_elements(p_rows) r, jsonb_array_elements(r->'weekdays') d where jsonb_typeof(d) <> 'boolean')
    or (select count(*) from jsonb_array_elements(p_rows)) <> (select count(distinct r->>'code') from jsonb_array_elements(p_rows) r)
    then raise exception 'Roster weekdays or employee codes are invalid'; end if;
  insert into public.attendance_rosters(effective_from, file_hash, filename, rows)
    values (p_effective, p_hash, p_filename, p_rows)
    on conflict (effective_from, file_hash) do nothing returning id into roster_id;
  insert into public.attendance_import_audit(actor, action, details)
    values (auth.uid(), case when roster_id is null then 'roster_duplicate_skipped' else 'roster_version_created' end,
      jsonb_build_object('roster_id', roster_id, 'effective_from', p_effective, 'filename', p_filename));
  return jsonb_build_object('duplicate', roster_id is null, 'id', roster_id);
end;
$$;

create function public.import_attendance_punches(p_hash text, p_filename text, p_rows jsonb)
returns jsonb language plpgsql security definer set search_path = '' as $$
declare new_id uuid; added_count integer; skipped_count integer; conflicts jsonb;
begin
  if not exists (select 1 from public.attendance_members where user_id = auth.uid()) then
    raise exception 'HR membership is required';
  end if;
  if p_rows is null or jsonb_typeof(p_rows) <> 'array' or jsonb_array_length(p_rows) not between 1 and 20000 then
    raise exception 'Upload between 1 and 20000 punch records';
  end if;
  -- ponytail: imports serialize per workspace; use per-employee locks if import throughput matters.
  perform pg_advisory_xact_lock(8142031);
  if exists (select 1 from public.attendance_imports where file_hash = p_hash) then
    insert into public.attendance_import_audit(actor, action, details)
      values (auth.uid(), 'punch_file_duplicate_skipped', jsonb_build_object('filename', p_filename));
    return jsonb_build_object('duplicate', true, 'added', 0, 'skipped', jsonb_array_length(p_rows), 'conflicts', '[]'::jsonb);
  end if;
  if exists (select 1 from jsonb_array_elements(p_rows) r where
    jsonb_typeof(r) <> 'object' or not (r ?& array['code','date','first','last'])
    or jsonb_typeof(r->'code') <> 'string' or length(r->>'code') not between 1 and 100
    or jsonb_typeof(r->'date') <> 'string' or jsonb_typeof(r->'first') <> 'string' or jsonb_typeof(r->'last') <> 'string')
    then raise exception 'Invalid punch row'; end if;
  if exists (select 1 from jsonb_to_recordset(p_rows) as r(code text, date date, first timestamp, last timestamp)
    where date is null or first is null or last is null or last < first or first::date <> date)
    or (select count(*) from jsonb_array_elements(p_rows)) <> (select count(distinct (r->>'code', r->>'date')) from jsonb_array_elements(p_rows) r)
    then raise exception 'Punch dates or duplicate employee/date records are invalid'; end if;
  select coalesce(jsonb_agg(jsonb_build_object('code', r.code, 'date', r.date, 'existingFirst', p.first_punch,
    'existingLast', p.last_punch, 'incomingFirst', r.first, 'incomingLast', r.last)), '[]'::jsonb)
    into conflicts from jsonb_to_recordset(p_rows) as r(code text, date date, first timestamp, last timestamp)
    join public.attendance_punches p on p.employee_code = r.code and p.attendance_date = r.date
    where p.first_punch <> r.first or p.last_punch <> r.last;
  if jsonb_array_length(conflicts) > 0 then
    insert into public.attendance_import_audit(actor, action, details)
      values (auth.uid(), 'punch_import_conflict_blocked', jsonb_build_object('filename', p_filename, 'conflicts', conflicts));
    return jsonb_build_object('duplicate', false, 'added', 0, 'skipped', 0, 'conflicts', conflicts);
  end if;
  select count(*) into skipped_count from jsonb_to_recordset(p_rows) as r(code text, date date, first timestamp, last timestamp)
    join public.attendance_punches p on p.employee_code = r.code and p.attendance_date = r.date;
  added_count := jsonb_array_length(p_rows) - skipped_count;
  insert into public.attendance_imports(file_hash, filename, added, skipped)
    values (p_hash, p_filename, added_count, skipped_count) returning id into new_id;
  insert into public.attendance_punches(employee_code, attendance_date, first_punch, last_punch, import_id)
    select r.code, r.date, r.first, r.last, new_id from jsonb_to_recordset(p_rows) as r(code text, date date, first timestamp, last timestamp)
    on conflict (employee_code, attendance_date) do nothing;
  insert into public.attendance_import_audit(actor, action, details)
    values (auth.uid(), 'punch_import_completed', jsonb_build_object('import_id', new_id, 'filename', p_filename, 'added', added_count, 'skipped', skipped_count));
  return jsonb_build_object('duplicate', false, 'added', added_count, 'skipped', skipped_count, 'conflicts', '[]'::jsonb);
end;
$$;
revoke all on function public.save_attendance_roster(date,text,text,jsonb) from public, anon;
revoke all on function public.import_attendance_punches(text,text,jsonb) from public, anon;
grant execute on function public.save_attendance_roster(date,text,text,jsonb) to authenticated;
grant execute on function public.import_attendance_punches(text,text,jsonb) to authenticated;
commit;
