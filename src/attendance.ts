export type Cell =
  string | number | boolean | Date | DateConstructor | null | undefined;
export type RosterRow = {
  code: string;
  name: string;
  base: string;
  office: string;
  weekdays: boolean[];
};
export type Punch = {
  code: string;
  date: string;
  first: string | null;
  last: string | null;
};
export type Holiday = { date: string; description: string };
export type RosterVersion = { effectiveFrom: string; roster: RosterRow[] };
export type Dataset = {
  roster: RosterRow[];
  rosterVersions?: RosterVersion[];
  punches: Punch[];
  issues: string[];
  start: string;
  end: string;
  holidays?: Holiday[];
  rulesVersion?: number;
};

const text = (value: Cell) => String(value ?? "").trim();
// Preserve leading zeros and internal characters; only trim edges and normalize case.
export const normalizeCode = (value: Cell) => text(value).toUpperCase();

function body(rows: Cell[][], headers: string[]) {
  const index = rows.findIndex((row) =>
    headers.every((header, i) => text(row[i]) === header),
  );
  if (index < 0) throw new Error(`Expected columns: ${headers.join(", ")}`);
  return rows
    .slice(index + 1)
    .map((row, i) => ({ row, number: index + i + 2 }))
    .filter(({ row }) => row.some((value) => text(value) !== ""));
}

export function parseRoster(rows: Cell[][]) {
  const roster: RosterRow[] = [];
  const issues: string[] = [];
  const codes = new Set<string>();
  for (const { row, number } of body(rows, [
    "Emp Code",
    "Name",
    "Base Location",
    "Office Location",
    "Monday",
    "Tuesday",
    "Wednesday",
    "Thursday",
    "Friday",
  ])) {
    const code = normalizeCode(row[0]);
    if (!code || !text(row[1]))
      throw new Error(
        `Roster row ${number}: employee code and name are required.`,
      );
    if (codes.has(code)) {
      issues.push(
        `Roster row ${number}: duplicate employee code ${code}; resolve the source file before saving.`,
      );
      continue;
    }
    codes.add(code);
    const weekdays = Array.from({ length: 5 }, (_, i) => {
      const value = text(row[i + 4]).toLowerCase();
      if (value !== "" && value !== "yes")
        throw new Error(`Roster row ${number}: weekday must be Yes or blank.`);
      return value === "yes";
    });
    roster.push({
      code,
      name: text(row[1]),
      base: text(row[2]),
      office: text(row[3]),
      weekdays,
    });
  }
  if (!roster.length) throw new Error("The roster has no employee records.");
  return { roster, issues };
}

// Spreadsheet wall-clock values carry no timezone. Preserve them rather than converting to local time.
export function excelDate(value: Cell) {
  const date =
    value instanceof Date
      ? value
      : typeof value === "number"
        ? new Date(Date.UTC(1899, 11, 30) + Math.round(value * 86_400_000))
        : null;
  if (!date || !Number.isFinite(date.getTime()))
    throw new Error("Expected an Excel date/time cell.");
  return date.toISOString().slice(0, 19);
}

export function parsePunches(rows: Cell[][]) {
  const punches: Punch[] = [];
  const pairs = new Map<string, Punch>();
  for (const { row, number } of body(rows, [
    "EmployeeCode",
    "EmployeeName",
    "Cardno",
    "AttDate",
    "FirstPunch",
    "EndPunch",
  ])) {
    try {
      const code = normalizeCode(row[0]);
      if (!code) throw new Error("Employee code is required.");
      const date = excelDate(row[3]).slice(0, 10);
      const first = text(row[4]) ? excelDate(row[4]) : null;
      const last = text(row[5]) ? excelDate(row[5]) : null;
      if (!first && !last) throw new Error("At least one punch is required.");
      if (first && last && last < first)
        throw new Error("End punch precedes first punch.");
      if ((first ?? last)!.slice(0, 10) !== date)
        throw new Error("Punch date differs from attendance date.");
      const key = `${code}/${date}`;
      const previous = pairs.get(key);
      if (previous) {
        if (previous.first === first && previous.last === last) continue;
        const times = [previous.first, previous.last, first, last]
          .filter((time): time is string => !!time)
          .sort();
        previous.first = times[0]!;
        previous.last = times[times.length - 1]!;
        continue;
      }
      const punch = { code, date, first, last };
      pairs.set(key, punch);
      punches.push(punch);
    } catch (error) {
      throw new Error(
        `Access-card row ${number}: ${error instanceof Error ? error.message : "Invalid record"}`,
      );
    }
  }
  if (!punches.length) throw new Error("The access-card sheet has no records.");
  return punches;
}

export function reconcile(data: Dataset) {
  // Old saved reports keep their original exact-code matching; new reports normalize codes.
  const codeKey =
    data.rulesVersion === 1
      ? (value: Cell) => String(value ?? "")
      : normalizeCode;
  if (
    !/^\d{4}-\d{2}-\d{2}$/.test(data.start) ||
    !/^\d{4}-\d{2}-\d{2}$/.test(data.end) ||
    data.start > data.end
  )
    throw new Error("Choose a valid reporting period.");
  const start = Date.parse(`${data.start}T00:00:00Z`);
  const end = Date.parse(`${data.end}T00:00:00Z`);
  if (
    !Number.isFinite(start) ||
    !Number.isFinite(end) ||
    end - start > 366 * 86_400_000
  )
    throw new Error("Reporting periods must be no longer than one year.");
  if (
    new Date(start).toISOString().slice(0, 10) !== data.start ||
    new Date(end).toISOString().slice(0, 10) !== data.end
  )
    throw new Error("Choose valid calendar dates.");
  const days: { date: string; weekday: number }[] = [];
  for (let time = start; time <= end; time += 86_400_000) {
    const day = new Date(time);
    days.push({
      date: day.toISOString().slice(0, 10),
      weekday: day.getUTCDay() - 1,
    });
  }
  const recorded = new Set(
    data.punches.map((punch) => `${codeKey(punch.code)}/${punch.date}`),
  );
  const holidays = new Set(
    (data.holidays ?? []).map((holiday) => holiday.date),
  );
  const versions = data.rosterVersions?.length
    ? [...data.rosterVersions].sort((a, b) =>
        a.effectiveFrom.localeCompare(b.effectiveFrom),
      )
    : [{ effectiveFrom: data.start, roster: data.roster }];
  if (versions[0]!.effectiveFrom > data.start)
    throw new Error(
      "There is no roster effective at the start of this period.",
    );
  const employeeMap = new Map<string, RosterRow>();
  const schedules = new Map<string, string[]>();
  for (const day of days) {
    const version = [...versions]
      .reverse()
      .find((item) => item.effectiveFrom <= day.date)!;
    const codes = new Set<string>();
    for (const employee of version.roster) {
      const code = codeKey(employee.code);
      if (!code || codes.has(code))
        throw new Error(
          "Resolve duplicate or blank employee codes in the roster.",
        );
      codes.add(code);
      employeeMap.set(code, employee);
      if (
        day.weekday >= 0 &&
        day.weekday < 5 &&
        !holidays.has(day.date) &&
        employee.weekdays[day.weekday]
      ) {
        const dates = schedules.get(code) ?? [];
        dates.push(day.date);
        schedules.set(code, dates);
      }
    }
  }
  return [...employeeMap.values()].map((employee) => {
    const code = codeKey(employee.code);
    const scheduled = schedules.get(code) ?? [];
    const missingDates = scheduled.filter(
      (date) => !recorded.has(`${code}/${date}`),
    );
    return {
      ...employee,
      scheduled: scheduled.length,
      recorded: scheduled.length - missingDates.length,
      missingDates,
      expectedDates: scheduled,
      compliance: scheduled.length
        ? ((scheduled.length - missingDates.length) / scheduled.length) * 100
        : null,
    };
  });
}

export function planPunchImport(existing: Punch[], incoming: Punch[]) {
  const records = new Map(
    existing.map((row) => [`${normalizeCode(row.code)}/${row.date}`, row]),
  );
  const added: Punch[] = [];
  const conflicts: { existing: Punch; incoming: Punch }[] = [];
  let skipped = 0;
  for (const row of incoming) {
    const previous = records.get(`${normalizeCode(row.code)}/${row.date}`);
    if (!previous) added.push(row);
    else if (previous.first === row.first && previous.last === row.last)
      skipped++;
    else conflicts.push({ existing: previous, incoming: row });
  }
  return { added, skipped, conflicts };
}

export function planRosterUpdate(existing: RosterRow[], incoming: RosterRow[]) {
  const before = new Map(existing.map((row) => [normalizeCode(row.code), row]));
  const after = new Map(incoming.map((row) => [normalizeCode(row.code), row]));
  const added = incoming.filter((row) => !before.has(normalizeCode(row.code)));
  const removed = existing.filter((row) => !after.has(normalizeCode(row.code)));
  const changed = incoming.filter((row) => {
    const old = before.get(normalizeCode(row.code));
    return (
      old &&
      (old.name !== row.name ||
        old.base !== row.base ||
        old.office !== row.office ||
        row.weekdays.some((value, index) => value !== old.weekdays[index]))
    );
  });
  return { added, removed, changed };
}

export function createReport(
  history: RosterVersion[],
  punches: Punch[],
  start: string,
  end: string,
  holidays: Holiday[] = [],
): Dataset {
  const versions = [...history].sort((a, b) =>
    a.effectiveFrom.localeCompare(b.effectiveFrom),
  );
  const baseline = [...versions]
    .reverse()
    .find((version) => version.effectiveFrom <= start);
  if (!baseline)
    throw new Error(
      "No roster covers the start date. Choose a later date or save an earlier roster version.",
    );
  const data: Dataset = {
    roster: [],
    rosterVersions: [
      baseline,
      ...versions.filter(
        (version) =>
          version.effectiveFrom > start && version.effectiveFrom <= end,
      ),
    ],
    punches,
    issues: [],
    start,
    end,
    holidays: holidays.map((holiday) => ({ ...holiday })),
    rulesVersion: 2,
  };
  data.roster = reconcile(data).map(
    ({ code, name, base, office, weekdays }) => ({
      code,
      name,
      base,
      office,
      weekdays,
    }),
  );
  return data;
}

export function summarizeAttendance(rows: ReturnType<typeof reconcile>) {
  const expected = rows.reduce((sum, row) => sum + row.scheduled, 0);
  const present = rows.reduce((sum, row) => sum + row.recorded, 0);
  const eligible = rows.filter((row) => row.scheduled > 0);
  const compare = (
    a: (typeof eligible)[number],
    b: (typeof eligible)[number],
  ) => b.recorded * a.scheduled - a.recorded * b.scheduled;
  const ordered = eligible.sort(
    (a, b) => compare(a, b) || a.code.localeCompare(b.code),
  );
  let rank = 0;
  const ranked = ordered.map((row, index) => {
    if (!index || compare(row, ordered[index - 1]!) !== 0) rank = index + 1;
    return { ...row, rank };
  });
  return {
    expected,
    present,
    absent: expected - present,
    compliance: expected ? (present / expected) * 100 : null,
    best: ranked.slice(0, 5),
    worst: [...ranked]
      .sort((a, b) => -compare(a, b) || a.code.localeCompare(b.code))
      .slice(0, 5),
  };
}

export function lastCompleteWeek(now = new Date()) {
  const today = new Intl.DateTimeFormat("en-CA", {
    timeZone: "Asia/Kolkata",
    year: "numeric",
    month: "2-digit",
    day: "2-digit",
  }).format(now);
  const monday = new Date(`${today}T00:00:00Z`);
  monday.setUTCDate(monday.getUTCDate() - ((monday.getUTCDay() + 6) % 7));
  const end = new Date(monday.getTime() - 86_400_000);
  const start = new Date(monday.getTime() - 7 * 86_400_000);
  return {
    start: start.toISOString().slice(0, 10),
    end: end.toISOString().slice(0, 10),
  };
}
