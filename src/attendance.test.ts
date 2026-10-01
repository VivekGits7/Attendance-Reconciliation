import { expect, test } from "vitest";
import {
  createReport,
  excelDate,
  lastCompleteWeek,
  normalizeCode,
  parsePunches,
  parseRoster,
  planPunchImport,
  planRosterUpdate,
  reconcile,
  summarizeAttendance,
} from "./attendance";

const header = [
  "Emp Code",
  "Name",
  "Base Location",
  "Office Location",
  "Monday",
  "Tuesday",
  "Wednesday",
  "Thursday",
  "Friday",
];
test("blank first row, text codes, duplicate guard, and scheduled-day matching", () => {
  const result = parseRoster([
    [],
    header,
    ["001", " Employee ", "", "", "Yes", "", "", "", ""],
    ["001", "Duplicate", "", "", "", "", "", "", ""],
  ]);
  expect(result.roster[0]?.code).toBe("001");
  expect(result.issues).toHaveLength(1);
  const data = {
    ...result,
    punches: [{ code: "001", date: "2026-09-08", first: "", last: "" }],
    start: "2026-09-07",
    end: "2026-09-14",
  };
  expect(reconcile(data)[0]?.missingDates).toEqual([
    "2026-09-07",
    "2026-09-14",
  ]);
  data.punches.push({ code: "001", date: "2026-09-07", first: "", last: "" });
  expect(reconcile(data)[0]?.recorded).toBe(1);
  expect(() => reconcile({ ...data, end: "2026-09-01" })).toThrow();
  expect(() => reconcile({ ...data, start: "2026-02-30" })).toThrow("calendar");
});
test("Excel serial dates preserve wall-clock values and invalid punches fail", () => {
  expect(excelDate(46266)).toBe("2026-09-01T00:00:00");
  expect(excelDate(46266.5)).toBe("2026-09-01T12:00:00");
  const headers = [
    "EmployeeCode",
    "EmployeeName",
    "Cardno",
    "AttDate",
    "FirstPunch",
    "EndPunch",
  ];
  const row = ["001", "Employee", "card", 46266, 46266.5, 46266.75];
  expect(parsePunches([headers, row])[0]?.date).toBe("2026-09-01");
  expect(parsePunches([headers, row, row])).toHaveLength(1);
  expect(
    parsePunches([
      headers,
      row,
      ["001", "Employee", "card", 46266, 46266.5, 46266.8],
    ])[0]?.last,
  ).toBe(excelDate(46266.8));
  expect(
    parsePunches([headers, ["001", "", "", 46268, null, 46268.75]])[0]?.first,
  ).toBeNull();
  expect(() =>
    parsePunches([headers, ["001", "", "", 46268, null, null]]),
  ).toThrow("At least one punch");
});

test("codes normalize case and edge whitespace without dropping leading zeros; names never determine matching", () => {
  expect(normalizeCode(" 00abc ")).toBe("00ABC");
  const result = parseRoster([
    header,
    [" ab01 ", "Roster name", "", "", "Yes", "", "", "", ""],
    ["AB01", "Duplicate", "", "", "Yes", "", "", "", ""],
  ]);
  expect(result.issues).toHaveLength(1);
  const rows = reconcile({
    roster: result.roster,
    punches: [
      {
        code: " Ab01 ",
        date: "2026-09-07",
        first: null,
        last: "2026-09-07T09:00:00",
      },
      {
        code: "OTHER",
        date: "2026-09-07",
        first: null,
        last: "2026-09-07T09:00:00",
      },
    ],
    issues: [],
    start: "2026-09-07",
    end: "2026-09-07",
  });
  expect(rows).toHaveLength(1);
  expect(rows[0]?.name).toBe("Roster name");
  expect(rows[0]?.compliance).toBe(100);
});

test("holidays, weekends, and blank weekdays do not contribute; zero-punch employees stay absent", () => {
  const roster = parseRoster([
    header,
    ["A", "Employee", "", "", "Yes", "Yes", "", "", "Yes"],
  ]).roster;
  const data = {
    roster,
    punches: [],
    issues: [],
    holidays: [{ date: "2026-09-08", description: "Holiday" }],
    start: "2026-09-07",
    end: "2026-09-13",
  };
  const row = reconcile(data)[0]!;
  expect(row.expectedDates).toEqual(["2026-09-07", "2026-09-11"]);
  expect(row.missingDates).toEqual(row.expectedDates);
  expect(row.compliance).toBe(0);
});

test("one punch counts without minimum hours; multiple same-day rows become one observed interval", () => {
  const headers = [
    "EmployeeCode",
    "EmployeeName",
    "Cardno",
    "AttDate",
    "FirstPunch",
    "EndPunch",
  ];
  const punches = parsePunches([
    headers,
    [" a ", "Different name", "", 46266, 46266.5, null],
    ["A", "", "", 46266, null, 46266.75],
  ]);
  expect(punches).toEqual([
    {
      code: "A",
      date: "2026-09-01",
      first: "2026-09-01T12:00:00",
      last: "2026-09-01T18:00:00",
    },
  ]);
  const roster = parseRoster([
    header,
    ["A", "Roster name", "", "", "", "Yes", "", "", ""],
  ]).roster;
  const single = parsePunches([headers, ["A", "", "", 46266, 46266.5, null]]);
  expect(
    reconcile({
      roster,
      punches: single,
      issues: [],
      start: "2026-09-01",
      end: "2026-09-01",
    })[0]?.recorded,
  ).toBe(1);
  expect(() =>
    parsePunches([headers, ["A", "", "", 46266, 46267.5, null]]),
  ).toThrow("Punch date");
});

test("compliance totals are weighted and zero-expected employees are not ranked", () => {
  const roster = parseRoster([
    header,
    ["A", "Five days", "", "", "Yes", "Yes", "Yes", "Yes", "Yes"],
    ["B", "One day", "", "", "Yes", "", "", "", ""],
    ["C", "Not scheduled", "", "", "", "", "", "", ""],
  ]).roster;
  const punches = ["07", "08", "09", "10", "11"].map((day) => ({
    code: "A",
    date: `2026-09-${day}`,
    first: null,
    last: "2026-09-07T09:00:00",
  }));
  const rows = reconcile({
    roster,
    punches,
    issues: [],
    start: "2026-09-07",
    end: "2026-09-13",
  });
  const summary = summarizeAttendance(rows);
  expect(summary.expected).toBe(6);
  expect(summary.present).toBe(5);
  expect(summary.absent).toBe(1);
  expect(summary.compliance).toBeCloseTo(83.333333);
  expect(summary.best.map((row) => row.code)).toEqual(["A", "B"]);
  expect(summary.worst.map((row) => row.code)).toEqual(["B", "A"]);
  expect(rows[2]?.compliance).toBeNull();
  expect(summarizeAttendance([]).compliance).toBeNull();
});

test("equal ratios share competition rank with stable code ordering and lists limited to five", () => {
  const rows = Array.from({ length: 8 }, (_, index) => ({
    code: `E${index}`,
    name: "Employee",
    base: "",
    office: "",
    weekdays: [],
    scheduled: index === 0 ? 2 : 4,
    recorded: index === 0 ? 1 : 2,
    missingDates: [],
    expectedDates: [],
    compliance: 50,
  }));
  const summary = summarizeAttendance(rows);
  expect(summary.best.map((row) => row.rank)).toEqual([1, 1, 1, 1, 1]);
  expect(summary.best.map((row) => row.code)).toEqual([
    "E0",
    "E1",
    "E2",
    "E3",
    "E4",
  ]);
  expect(summary.worst).toHaveLength(5);
  expect(rows[7]?.code).toBe("E7");
  const withLowerScore = [
    ...rows.slice(0, 2),
    { ...rows[2]!, recorded: 0, compliance: 0 },
  ];
  expect(
    summarizeAttendance(withLowerScore).best.map((row) => row.rank),
  ).toEqual([1, 1, 3]);
});

test("holiday snapshots do not change when settings change later", () => {
  const roster = parseRoster([
    header,
    ["A", "Employee", "", "", "Yes", "", "", "", ""],
  ]).roster;
  const holidays = [{ date: "2026-09-07", description: "Holiday" }];
  const report = createReport(
    [{ effectiveFrom: "2026-09-01", roster }],
    [],
    "2026-09-07",
    "2026-09-07",
    holidays,
  );
  holidays[0]!.date = "2026-09-08";
  expect(reconcile(report)[0]?.scheduled).toBe(0);
  expect(report.rulesVersion).toBe(2);
});

test("legacy saved reports retain exact-code matching instead of silently changing historical findings", () => {
  const roster = parseRoster([
    header,
    ["A", "Employee", "", "", "Yes", "", "", "", ""],
  ]).roster;
  const snapshot = {
    roster,
    punches: [
      {
        code: "a",
        date: "2026-09-07",
        first: "2026-09-07T09:00:00",
        last: null,
      },
    ],
    issues: [],
    start: "2026-09-07",
    end: "2026-09-07",
    rulesVersion: 1,
  };
  expect(reconcile(snapshot)[0]?.recorded).toBe(0);
  expect(reconcile({ ...snapshot, rulesVersion: 2 })[0]?.recorded).toBe(1);
});

test("last week is the last complete Monday–Sunday in Kolkata, including month/year boundaries", () => {
  expect(lastCompleteWeek(new Date("2026-09-30T12:00:00Z"))).toEqual({
    start: "2026-09-21",
    end: "2026-09-27",
  });
  expect(lastCompleteWeek(new Date("2026-01-01T12:00:00Z"))).toEqual({
    start: "2025-12-22",
    end: "2025-12-28",
  });
  expect(lastCompleteWeek(new Date("2026-09-27T20:00:00Z"))).toEqual({
    start: "2026-09-21",
    end: "2026-09-27",
  });
});

test("repeated uploads skip identical records, append new dates, and flag changes", () => {
  const original = {
    code: "001",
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
  expect(planPunchImport([original], [original])).toEqual({
    added: [],
    skipped: 1,
    conflicts: [],
  });
  expect(planPunchImport([original], [original, next])).toEqual({
    added: [next],
    skipped: 1,
    conflicts: [],
  });
  const changed = { ...original, last: "2026-09-01T18:00:00" };
  expect(planPunchImport([original], [changed]).conflicts).toEqual([
    { existing: original, incoming: changed },
  ]);
  expect(original.last).toBe("2026-09-01T17:00:00");
});

test("roster updates apply from the effective date and preserve earlier schedules", () => {
  const oldRoster = parseRoster([
    header,
    ["001", "Employee", "", "", "Yes", "", "", "", ""],
  ]).roster;
  const newRoster = parseRoster([
    header,
    ["001", "Employee", "", "", "", "Yes", "", "", ""],
  ]).roster;
  const data = {
    roster: newRoster,
    rosterVersions: [
      { effectiveFrom: "2026-09-01", roster: oldRoster },
      { effectiveFrom: "2026-09-08", roster: newRoster },
    ],
    punches: [],
    issues: [],
    start: "2026-09-07",
    end: "2026-09-15",
  };
  expect(reconcile(data)[0]?.missingDates).toEqual([
    "2026-09-07",
    "2026-09-08",
    "2026-09-15",
  ]);
  expect(() => reconcile({ ...data, start: "2026-08-01" })).toThrow(
    "no roster",
  );
  const removed = {
    ...data,
    rosterVersions: [
      { effectiveFrom: "2026-09-01", roster: oldRoster },
      { effectiveFrom: "2026-09-08", roster: [] },
    ],
  };
  expect(reconcile(removed)[0]?.missingDates).toEqual(["2026-09-07"]);
});

test("roster approval identifies additions, removals, and schedule changes", () => {
  const before = parseRoster([
    header,
    ["001", "Employee A", "", "", "Yes", "", "", "", ""],
    ["002", "Employee B", "", "", "Yes", "", "", "", ""],
  ]).roster;
  const after = parseRoster([
    header,
    ["001", "Employee A", "", "", "", "Yes", "", "", ""],
    ["003", "Employee C", "", "", "Yes", "", "", "", ""],
  ]).roster;
  const changes = planRosterUpdate(before, after);
  expect(changes.added.map((row) => row.code)).toEqual(["003"]);
  expect(changes.removed.map((row) => row.code)).toEqual(["002"]);
  expect(changes.changed.map((row) => row.code)).toEqual(["001"]);
  expect(planRosterUpdate(before, before)).toEqual({
    added: [],
    removed: [],
    changed: [],
  });
});

test("new reports exclude employees removed before the period but retain within-period history", () => {
  const old = parseRoster([
    header,
    ["001", "Former employee", "", "", "Yes", "", "", "", ""],
  ]).roster;
  const current = parseRoster([
    header,
    ["002", "Current employee", "", "", "Yes", "", "", "", ""],
  ]).roster;
  const history = [
    { effectiveFrom: "2026-01-01", roster: old },
    { effectiveFrom: "2026-09-08", roster: current },
  ];
  expect(
    createReport(history, [], "2026-09-14", "2026-09-14").roster.map(
      (row) => row.code,
    ),
  ).toEqual(["002"]);
  expect(
    createReport(history, [], "2026-09-07", "2026-09-14").roster.map(
      (row) => row.code,
    ),
  ).toEqual(["001", "002"]);
  expect(() => createReport(history, [], "2025-12-01", "2025-12-10")).toThrow(
    "No roster covers",
  );
});
