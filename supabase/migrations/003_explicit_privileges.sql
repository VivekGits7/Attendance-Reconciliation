begin;
-- Supabase projects may automatically grant broad privileges on newly created tables.
revoke all on public.attendance_members, public.attendance_batches, public.attendance_reviews,
  public.attendance_audit, public.attendance_rosters, public.attendance_imports,
  public.attendance_punches, public.attendance_import_audit from anon, authenticated;
grant select on public.attendance_members, public.attendance_audit, public.attendance_rosters,
  public.attendance_imports, public.attendance_punches, public.attendance_import_audit to authenticated;
grant select, insert on public.attendance_batches to authenticated;
grant select, insert, update on public.attendance_reviews to authenticated;
revoke all on function public.save_attendance_roster(date,text,text,jsonb),
  public.import_attendance_punches(text,text,jsonb) from public, anon;
grant execute on function public.save_attendance_roster(date,text,text,jsonb),
  public.import_attendance_punches(text,text,jsonb) to authenticated;
revoke all on function public.audit_attendance() from public, anon, authenticated;
commit;
