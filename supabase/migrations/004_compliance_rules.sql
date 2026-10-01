begin;

-- A single observed punch is sufficient; missing times remain null, not invented.
alter table public.attendance_punches alter column first_punch drop not null;
alter table public.attendance_punches alter column last_punch drop not null;
alter table public.attendance_punches drop constraint attendance_punches_check;
alter table public.attendance_punches add constraint attendance_punches_valid_times check (
  (first_punch is not null or last_punch is not null)
  and coalesce(first_punch, last_punch)::date = attendance_date
  and (first_punch is null or last_punch is null or last_punch >= first_punch)
);
-- Preserve old records. Fail safely if legacy codes collide, instead of merging HR evidence.
create unique index attendance_punches_normalized_code_date
  on public.attendance_punches (upper(btrim(employee_code)), attendance_date);

create table public.attendance_holidays (
  date date primary key,
  description text not null check (length(btrim(description)) between 1 and 200)
);
alter table public.attendance_holidays enable row level security;
revoke all on public.attendance_holidays from anon, authenticated;
grant select, insert, delete on public.attendance_holidays to authenticated;
create policy "Members read holidays" on public.attendance_holidays for select to authenticated
  using (exists (select 1 from public.attendance_members where user_id = auth.uid()));
create policy "Members add holidays" on public.attendance_holidays for insert to authenticated
  with check (exists (select 1 from public.attendance_members where user_id = auth.uid()));
create policy "Members remove holidays" on public.attendance_holidays for delete to authenticated
  using (exists (select 1 from public.attendance_members where user_id = auth.uid()));

create function public.audit_attendance_holiday() returns trigger
language plpgsql security definer set search_path = '' as $$
begin
  if not exists (select 1 from public.attendance_members where user_id = auth.uid()) then
    raise exception 'HR membership is required';
  end if;
  insert into public.attendance_import_audit(actor, action, details)
    values (auth.uid(), 'holiday_' || lower(TG_OP), jsonb_build_object(
      'before', case when TG_OP = 'DELETE' then to_jsonb(old) else null end,
      'after', case when TG_OP = 'INSERT' then to_jsonb(new) else null end));
  if TG_OP = 'DELETE' then return old; end if;
  return new;
end;
$$;
revoke all on function public.audit_attendance_holiday() from public, anon, authenticated;
create trigger audit_holiday after insert or delete on public.attendance_holidays
  for each row execute function public.audit_attendance_holiday();

create or replace function public.save_attendance_roster(p_effective date, p_hash text, p_filename text, p_rows jsonb)
returns jsonb language plpgsql security definer set search_path = '' as $$
declare roster_id bigint;
begin
  if not exists (select 1 from public.attendance_members where user_id = auth.uid()) then
    raise exception 'HR membership is required';
  end if;
  if p_effective is null or p_rows is null or jsonb_typeof(p_rows) <> 'array' then
    raise exception 'A valid roster and effective date are required';
  end if;
  if jsonb_array_length(p_rows) not between 1 and 20000 then raise exception 'Invalid roster size'; end if;
  if exists (select 1 from jsonb_array_elements(p_rows) r where
    jsonb_typeof(r) <> 'object' or not (r ?& array['code','name','base','office','weekdays'])
    or jsonb_typeof(r->'code') <> 'string' or length(btrim(r->>'code')) not between 1 and 100
    or jsonb_typeof(r->'name') <> 'string' or length(btrim(r->>'name')) = 0
    or jsonb_typeof(r->'base') <> 'string' or jsonb_typeof(r->'office') <> 'string'
    or jsonb_typeof(r->'weekdays') <> 'array') then raise exception 'Invalid roster row'; end if;
  select jsonb_agg(jsonb_set(r, '{code}', to_jsonb(upper(btrim(r->>'code')))) order by ordinal)
    into p_rows from jsonb_array_elements(p_rows) with ordinality as entries(r, ordinal);
  if exists (select 1 from jsonb_array_elements(p_rows) r where jsonb_array_length(r->'weekdays') <> 5)
    or exists (select 1 from jsonb_array_elements(p_rows) r, jsonb_array_elements(r->'weekdays') d where jsonb_typeof(d) <> 'boolean')
    or (select count(*) from jsonb_array_elements(p_rows)) <> (select count(distinct r->>'code') from jsonb_array_elements(p_rows) r)
    then raise exception 'Roster weekdays or normalized employee codes are invalid'; end if;
  insert into public.attendance_rosters(effective_from, file_hash, filename, rows)
    values (p_effective, p_hash, p_filename, p_rows)
    on conflict (effective_from, file_hash) do nothing returning id into roster_id;
  insert into public.attendance_import_audit(actor, action, details)
    values (auth.uid(), case when roster_id is null then 'roster_duplicate_skipped' else 'roster_version_created' end,
      jsonb_build_object('roster_id', roster_id, 'effective_from', p_effective, 'filename', p_filename));
  return jsonb_build_object('duplicate', roster_id is null, 'id', roster_id);
end;
$$;

create or replace function public.import_attendance_punches(p_hash text, p_filename text, p_rows jsonb)
returns jsonb language plpgsql security definer set search_path = '' as $$
declare new_id uuid; added_count integer; skipped_count integer; conflicts jsonb;
begin
  if not exists (select 1 from public.attendance_members where user_id = auth.uid()) then
    raise exception 'HR membership is required';
  end if;
  if p_rows is null or jsonb_typeof(p_rows) <> 'array' then raise exception 'Invalid punch records'; end if;
  if jsonb_array_length(p_rows) not between 1 and 20000 then raise exception 'Upload between 1 and 20000 punch records'; end if;
  -- ponytail: imports serialize per workspace; use per-employee locks if import throughput matters.
  perform pg_advisory_xact_lock(8142031);
  if exists (select 1 from public.attendance_imports where file_hash = p_hash) then
    insert into public.attendance_import_audit(actor, action, details)
      values (auth.uid(), 'punch_file_duplicate_skipped', jsonb_build_object('filename', p_filename));
    return jsonb_build_object('duplicate', true, 'added', 0, 'skipped', jsonb_array_length(p_rows), 'conflicts', '[]'::jsonb);
  end if;
  if exists (select 1 from jsonb_array_elements(p_rows) r where
    jsonb_typeof(r) <> 'object' or not (r ?& array['code','date','first','last'])
    or jsonb_typeof(r->'code') <> 'string' or length(btrim(r->>'code')) not between 1 and 100
    or jsonb_typeof(r->'date') <> 'string' or r->>'date' !~ '^[0-9]{4}-[0-9]{2}-[0-9]{2}$'
    or jsonb_typeof(r->'first') not in ('string','null') or jsonb_typeof(r->'last') not in ('string','null')
    or (r->>'first' is not null and r->>'first' !~ '^[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}$')
    or (r->>'last' is not null and r->>'last' !~ '^[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}$'))
    then raise exception 'Invalid punch row'; end if;
  select jsonb_agg(jsonb_set(r, '{code}', to_jsonb(upper(btrim(r->>'code')))) order by ordinal)
    into p_rows from jsonb_array_elements(p_rows) with ordinality as entries(r, ordinal);
  if exists (select 1 from jsonb_to_recordset(p_rows) as r(code text, date date, first timestamp, last timestamp)
    where date is null or (first is null and last is null) or last < first or coalesce(first, last)::date <> date)
    or (select count(*) from jsonb_array_elements(p_rows)) <> (select count(distinct (r->>'code', r->>'date')) from jsonb_array_elements(p_rows) r)
    then raise exception 'Punch dates or duplicate employee/date records are invalid'; end if;
  select coalesce(jsonb_agg(jsonb_build_object('code', r.code, 'date', r.date, 'existingFirst', p.first_punch,
    'existingLast', p.last_punch, 'incomingFirst', r.first, 'incomingLast', r.last)), '[]'::jsonb)
    into conflicts from jsonb_to_recordset(p_rows) as r(code text, date date, first timestamp, last timestamp)
    join public.attendance_punches p on upper(btrim(p.employee_code)) = r.code and p.attendance_date = r.date
    where p.first_punch is distinct from r.first or p.last_punch is distinct from r.last;
  if jsonb_array_length(conflicts) > 0 then
    insert into public.attendance_import_audit(actor, action, details)
      values (auth.uid(), 'punch_import_conflict_blocked', jsonb_build_object('filename', p_filename, 'conflicts', conflicts));
    return jsonb_build_object('duplicate', false, 'added', 0, 'skipped', 0, 'conflicts', conflicts);
  end if;
  select count(*) into skipped_count from jsonb_to_recordset(p_rows) as r(code text, date date, first timestamp, last timestamp)
    join public.attendance_punches p on upper(btrim(p.employee_code)) = r.code and p.attendance_date = r.date;
  added_count := jsonb_array_length(p_rows) - skipped_count;
  insert into public.attendance_imports(file_hash, filename, added, skipped)
    values (p_hash, p_filename, added_count, skipped_count) returning id into new_id;
  insert into public.attendance_punches(employee_code, attendance_date, first_punch, last_punch, import_id)
    select r.code, r.date, r.first, r.last, new_id from jsonb_to_recordset(p_rows) as r(code text, date date, first timestamp, last timestamp)
    on conflict do nothing;
  insert into public.attendance_import_audit(actor, action, details)
    values (auth.uid(), 'punch_import_completed', jsonb_build_object('import_id', new_id, 'filename', p_filename, 'added', added_count, 'skipped', skipped_count));
  return jsonb_build_object('duplicate', false, 'added', added_count, 'skipped', skipped_count, 'conflicts', '[]'::jsonb);
end;
$$;
-- Replacing functions preserves existing grants; reaffirm the browser-only RPC boundary.
revoke all on function public.save_attendance_roster(date,text,text,jsonb), public.import_attendance_punches(text,text,jsonb) from public, anon;
grant execute on function public.save_attendance_roster(date,text,text,jsonb), public.import_attendance_punches(text,text,jsonb) to authenticated;
commit;
