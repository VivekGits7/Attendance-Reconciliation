import { SQL } from "bun";
import assert from "node:assert/strict";

const env = await Bun.file(new URL("../.env", import.meta.url)).text();
const connection =
  process.env["DB-CONNECTION-STRING"] ??
  env
    .match(/^DB-CONNECTION-STRING\s*=\s*(.+)$/m)?.[1]
    ?.trim()
    .replace(/^(['"])(.*)\1$/, "$2");
if (!connection) throw new Error("DB-CONNECTION-STRING is missing.");
const sql = new SQL(connection, { max: 1 });
const rollback = new Error("Expected rollback");
let stage = "initialization";
try {
  await sql.begin(async (tx) => {
    const user = crypto.randomUUID();
    await tx`insert into auth.users(id, email) values (${user}, ${`attendance-check-${user}@example.invalid`})`;
    await tx`insert into public.attendance_members(user_id) values (${user})`;
    await tx`select set_config('request.jwt.claims', ${JSON.stringify({ sub: user, role: "authenticated" })}, true)`;
    await tx.unsafe("set local role authenticated");
    stage = "roster version and duplicate checks";
    const employeeCode = `check-${user}`.toUpperCase();
    const roster = [
      {
        code: employeeCode,
        name: "Synthetic check",
        base: "",
        office: "",
        weekdays: [true, false, false, false, false],
      },
    ];
    const hash = crypto.randomUUID().replaceAll("-", "").repeat(2);
    const rosterResult =
      await tx`select public.save_attendance_roster('2026-01-01', ${hash}, 'check.xlsx', ${JSON.stringify(roster)}::text::jsonb) as result`;
    assert.equal(rosterResult[0].result.duplicate, false);
    const rosterRepeat =
      await tx`select public.save_attendance_roster('2026-01-01', ${hash}, 'check.xlsx', ${JSON.stringify(roster)}::text::jsonb) as result`;
    assert.equal(rosterRepeat[0].result.duplicate, true);

    const original = {
      code: employeeCode,
      date: "2026-09-01",
      first: "2026-09-01T09:00:00",
      last: "2026-09-01T17:00:00",
    };
    const next = {
      ...original,
      date: "2026-09-02",
      first: "2026-09-02T09:00:00",
      last: "2026-09-02T17:00:00",
    };
    stage = "initial punch import";
    const first =
      await tx`select public.import_attendance_punches(${hash}, 'check.xlsx', ${JSON.stringify([original])}::text::jsonb) as result`;
    assert.equal(first[0].result.added, 1);
    stage = "same file import";
    const repeated =
      await tx`select public.import_attendance_punches(${hash}, 'check.xlsx', ${JSON.stringify([original])}::text::jsonb) as result`;
    assert.equal(repeated[0].result.duplicate, true);
    stage = "overlapping file import";
    const overlapHash = crypto.randomUUID().replaceAll("-", "").repeat(2);
    const overlap =
      await tx`select public.import_attendance_punches(${overlapHash}, 'overlap.xlsx', ${JSON.stringify([original, next])}::text::jsonb) as result`;
    assert.equal(overlap[0].result.added, 1);
    assert.equal(overlap[0].result.skipped, 1);
    stage = "conflicting import is atomic";
    const changed = { ...original, last: "2026-09-01T18:00:00" };
    const third = {
      ...original,
      date: "2026-09-03",
      first: "2026-09-03T09:00:00",
      last: "2026-09-03T17:00:00",
    };
    const conflictHash = crypto.randomUUID().replaceAll("-", "").repeat(2);
    const conflict =
      await tx`select public.import_attendance_punches(${conflictHash}, 'conflict.xlsx', ${JSON.stringify([changed, third])}::text::jsonb) as result`;
    assert.equal(conflict[0].result.conflicts.length, 1);
    const count =
      await tx`select count(*)::int as total from public.attendance_punches where employee_code = ${original.code}`;
    assert.equal(count[0].total, 2);

    stage = "single-punch normalization";
    const single = {
      code: ` ${employeeCode.toLowerCase()} `,
      date: "2026-09-03",
      first: null,
      last: "2026-09-03T09:00:00",
    };
    const singleHash = crypto.randomUUID().replaceAll("-", "").repeat(2);
    const singleResult =
      await tx`select public.import_attendance_punches(${singleHash}, 'single.xlsx', ${JSON.stringify([single])}::text::jsonb) as result`;
    assert.equal(singleResult[0].result.added, 1);
    const singleRepeatHash = crypto.randomUUID().replaceAll("-", "").repeat(2);
    const singleRepeat =
      await tx`select public.import_attendance_punches(${singleRepeatHash}, 'single-repeat.xlsx', ${JSON.stringify([{ ...single, code: employeeCode }])}::text::jsonb) as result`;
    assert.equal(singleRepeat[0].result.skipped, 1);

    stage = "holiday mutation audit";
    // Find a free synthetic date without modifying any existing holiday.
    const freeDate =
      await tx`select day::date::text as date from generate_series('2199-01-01'::date, '2199-12-31'::date, interval '1 day') day
      where not exists (select 1 from public.attendance_holidays h where h.date = day::date) limit 1`;
    assert(freeDate.length, "A free synthetic holiday date is required");
    await tx`insert into public.attendance_holidays(date, description) values (${freeDate[0].date}::date, 'Synthetic check')`;
    await tx`delete from public.attendance_holidays where date = ${freeDate[0].date}::date`;
    const holidayEvents =
      await tx`select action from public.attendance_import_audit where actor = ${user} and action like 'holiday_%' order by id`;
    assert.deepEqual(
      holidayEvents.map((row: { action: string }) => row.action),
      ["holiday_insert", "holiday_delete"],
    );

    stage = "report review audit";
    const dataset = {
      roster,
      punches: [original, next],
      start: "2026-09-01",
      end: "2026-09-02",
      issues: [],
    };
    const batch =
      await tx`insert into public.attendance_batches(label, dataset) values ('Synthetic database check', ${JSON.stringify(dataset)}::text::jsonb) returning id`;
    await tx`insert into public.attendance_reviews(batch_id, employee_code, reviewed) values (${batch[0].id}, ${original.code}, true)`;
    const events =
      await tx`select count(*)::int as total from public.attendance_audit where batch_id = ${batch[0].id}`;
    assert.equal(events[0].total, 2);
    stage = "direct writes and anonymous access are denied";
    const permissions =
      await tx`select has_table_privilege('authenticated', 'public.attendance_punches', 'INSERT') as punch_write,
      has_table_privilege('authenticated', 'public.attendance_import_audit', 'UPDATE') as audit_write,
      has_function_privilege('anon', 'public.import_attendance_punches(text,text,jsonb)', 'EXECUTE') as anon_import`;
    assert.equal(permissions[0].punch_write, false);
    assert.equal(permissions[0].audit_write, false);
    assert.equal(permissions[0].anon_import, false);
    stage = "nonmember reads are denied";
    await tx`select set_config('request.jwt.claims', ${JSON.stringify({ sub: crypto.randomUUID(), role: "authenticated" })}, true)`;
    const hidden =
      await tx`select count(*)::int as total from public.attendance_punches`;
    assert.equal(hidden[0].total, 0);
    const hiddenHolidays =
      await tx`select count(*)::int as total from public.attendance_holidays`;
    assert.equal(hiddenHolidays[0].total, 0);
    throw rollback;
  });
} catch (error) {
  if (error === rollback)
    console.log(
      "Database checks passed: imports, conflicts, audit, and access policies. All test data rolled back.",
    );
  else {
    const code =
      error && typeof error === "object" && "code" in error
        ? String(error.code)
        : "assertion";
    console.error(
      `Database check failed at: ${stage} (code ${code}). No test data retained.`,
    );
    if (code === "ERR_POSTGRES_SERVER_ERROR" && error instanceof Error)
      console.error(error.message);
    if (
      error &&
      typeof error === "object" &&
      "message" in error &&
      code !== "assertion"
    ) {
      // SQL statement errors do not include connection configuration. Suppress all connection errors.
      if (/^[0-9A-Z]{5}$/.test(code)) console.error(String(error.message));
    }
    process.exitCode = 1;
  }
} finally {
  await sql.close();
}
