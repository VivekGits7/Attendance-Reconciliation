import { SQL } from "bun";

const connection = process.env.DB_CONNECTION_STRING;
if (!connection) throw new Error("DB_CONNECTION_STRING is missing.");
const sql = new SQL(connection, { max: 1 });
try {
  for (const migration of [
    { file: "001_attendance.sql", table: "public.attendance_batches" },
    { file: "002_recurring_imports.sql", table: "public.attendance_punches" },
  ]) {
    const existing =
      await sql`select to_regclass(${migration.table}) as table_name`;
    if (existing[0].table_name) {
      console.log(`${migration.file}: already installed`);
      continue;
    }
    await sql.unsafe(
      await Bun.file(
        new URL(`../supabase/migrations/${migration.file}`, import.meta.url),
      ).text(),
    );
    console.log(`${migration.file}: installed`);
  }
  await sql.unsafe(
    await Bun.file(
      new URL(
        "../supabase/migrations/003_explicit_privileges.sql",
        import.meta.url,
      ),
    ).text(),
  );
  const holidays =
    await sql`select to_regclass('public.attendance_holidays') as table_name`;
  if (!holidays[0].table_name) {
    await sql.unsafe(
      await Bun.file(
        new URL(
          "../supabase/migrations/004_compliance_rules.sql",
          import.meta.url,
        ),
      ).text(),
    );
    console.log("004_compliance_rules.sql: installed");
  } else console.log("004_compliance_rules.sql: already installed");
  console.log(
    "Attendance schema and explicit privileges installed. Add approved HR users to attendance_members before signing in.",
  );
} catch {
  // Driver errors can contain connection details. Keep credentials out of command output.
  console.error(
    "Migration failed. Check connectivity and whether the attendance tables already exist in Supabase.",
  );
  process.exitCode = 1;
} finally {
  await sql.close();
}
