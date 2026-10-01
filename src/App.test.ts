// @vitest-environment happy-dom
import { afterEach, expect, test, vi } from "vitest";
import { flushPromises, mount } from "@vue/test-utils";
import App from "./App.vue";
import type { Dataset, Holiday, RosterRow } from "./attendance";

const state = vi.hoisted(() => ({
  signedIn: false,
  member: false,
  report: null as Dataset | null,
  reviews: [] as { employee_code: string; reviewed: boolean; note: string }[],
  holidays: [] as Holiday[],
  rosters: [] as { id: number; effective_from: string; rows: RosterRow[] }[],
  holidayError: null as { code: string; message: string } | null,
}));
vi.mock("./supabase", () => ({
  supabase: {
    auth: {
      onAuthStateChange: () => ({
        data: { subscription: { unsubscribe: vi.fn() } },
      }),
      getSession: async () => ({
        data: {
          session: state.signedIn
            ? { user: { email: "hr@example.test" } }
            : null,
        },
        error: null,
      }),
    },
    from: (table: string) => {
      const result = {
        data:
          table === "attendance_members" && state.member
            ? [{ user_id: "test-user" }]
            : table === "attendance_batches" && state.report
              ? [{ id: "test-report", label: "September report" }]
              : table === "attendance_reviews"
                ? state.reviews
                : table === "attendance_holidays"
                  ? state.holidays
                  : table === "attendance_rosters"
                    ? state.rosters
                    : [],
        error: table === "attendance_holidays" ? state.holidayError : null,
      };
      const query = {
        select: () => query,
        gte: () => query,
        lte: () => query,
        insert: (row: Holiday) => {
          if (table === "attendance_holidays") state.holidays.push(row);
          return query;
        },
        eq: () => query,
        single: async () => ({ data: { dataset: state.report }, error: null }),
        order: () => query,
        limit: async () => result,
        range: async (from: number, to: number) => ({
          ...result,
          data: result.data.slice(from, to + 1),
        }),
        then: (resolve: (value: typeof result) => unknown) =>
          Promise.resolve(result).then(resolve),
      };
      return query;
    },
  },
}));
afterEach(() => {
  state.signedIn = false;
  state.member = false;
  state.report = null;
  state.reviews = [];
  state.holidays = [];
  state.rosters = [];
  state.holidayError = null;
});

test("changing selected dates disables review of the displayed report", async () => {
  state.signedIn = true;
  state.member = true;
  state.report = {
    roster: [
      {
        code: "TEST-1",
        name: "Employee",
        base: "",
        office: "",
        weekdays: [true, false, false, false, false],
      },
    ],
    punches: [],
    issues: [],
    start: "2026-09-07",
    end: "2026-09-07",
  };
  const wrapper = mount(App);
  await flushPromises();
  await wrapper.get("select").setValue("test-report");
  await flushPromises();
  expect(wrapper.get(".review-button").attributes("disabled")).toBeUndefined();
  await wrapper.findAll('input[type="date"]')[0]!.setValue("2026-09-08");
  expect(wrapper.get(".review-button").attributes("disabled")).toBeDefined();
  expect(wrapper.text()).toContain("Generate again to apply the new dates");
  wrapper.unmount();
});

test("review counts include records beyond the first API page", async () => {
  state.signedIn = true;
  state.member = true;
  const roster = Array.from({ length: 1005 }, (_, index) => ({
    code: `TEST-${index}`,
    name: `Employee ${index}`,
    base: "",
    office: "",
    weekdays: [true, false, false, false, false],
  }));
  state.report = {
    roster,
    punches: [],
    issues: [],
    start: "2026-09-07",
    end: "2026-09-07",
  };
  state.reviews = roster.map((row) => ({
    employee_code: row.code,
    reviewed: true,
    note: "",
  }));
  const wrapper = mount(App);
  await flushPromises();
  await wrapper.get("select").setValue("test-report");
  await flushPromises();
  expect(wrapper.get(".records-panel .panel-heading p").text()).toContain(
    "1005 reviewed by HR",
  );
  wrapper.unmount();
});

test("logged-out users cannot see upload controls", async () => {
  const wrapper = mount(App);
  await flushPromises();
  expect(wrapper.find('input[type="file"]').exists()).toBe(false);
  expect(wrapper.find('input[type="password"]').exists()).toBe(true);
  wrapper.unmount();
});

test("signed-in nonmembers cannot upload", async () => {
  state.signedIn = true;
  const wrapper = mount(App);
  await flushPromises();
  expect(wrapper.find('input[type="file"]').exists()).toBe(false);
  expect(wrapper.text()).toContain("needs HR membership");
  wrapper.unmount();
});

test("approved HR users have separate uploads; punches wait for the initial roster", async () => {
  state.signedIn = true;
  state.member = true;
  const wrapper = mount(App);
  await flushPromises();
  const inputs = wrapper.findAll('input[type="file"]');
  expect(inputs).toHaveLength(2);
  expect(inputs[0]!.attributes("disabled")).toBeUndefined();
  expect(inputs[1]!.attributes("disabled")).toBeDefined();
  expect(wrapper.text()).toContain("Access-card uploads");
  wrapper.unmount();
});

test("employee register paginates and resets the page when search changes", async () => {
  state.signedIn = true;
  state.member = true;
  state.report = {
    roster: Array.from({ length: 30 }, (_, index) => ({
      code: `TEST-${index}`,
      name: `Employee ${index}`,
      base: "",
      office: "",
      weekdays: [true, false, false, false, false],
    })),
    punches: [],
    issues: [],
    start: "2026-09-07",
    end: "2026-09-07",
  };
  const wrapper = mount(App);
  await flushPromises();
  await wrapper.get("select").setValue("test-report");
  await flushPromises();
  expect(wrapper.findAll(".employee-table tbody tr")).toHaveLength(10);
  await wrapper.get('select[aria-label="Rows per page"]').setValue("25");
  expect(wrapper.findAll(".employee-table tbody tr")).toHaveLength(25);
  await wrapper.get('button[aria-label="Next page"]').trigger("click");
  expect(wrapper.findAll(".employee-table tbody tr")).toHaveLength(5);
  await wrapper.get('input[type="search"]').setValue("TEST-0");
  expect(wrapper.findAll(".employee-table tbody tr")).toHaveLength(1);
  expect(
    wrapper.get('button[aria-label="Previous page"]').attributes("disabled"),
  ).toBeDefined();
  expect(wrapper.text()).toContain("Employee 0");
  wrapper.unmount();
});

test("dashboard displays compliance totals, rankings, and flags fully absent employees", async () => {
  state.signedIn = state.member = true;
  state.report = {
    roster: [
      {
        code: "A",
        name: "Present employee",
        base: "",
        office: "",
        weekdays: [true, false, false, false, false],
      },
      {
        code: "B",
        name: "Absent employee",
        base: "",
        office: "",
        weekdays: [true, false, false, false, false],
      },
      {
        code: "C",
        name: "No schedule",
        base: "",
        office: "",
        weekdays: [false, false, false, false, false],
      },
    ],
    punches: [
      {
        code: "A",
        date: "2026-09-07",
        first: "2026-09-07T09:00:00",
        last: null,
      },
    ],
    issues: [],
    start: "2026-09-07",
    end: "2026-09-07",
    holidays: [],
    rulesVersion: 2,
  };
  const wrapper = mount(App);
  await flushPromises();
  await wrapper.get("select").setValue("test-report");
  await flushPromises();
  expect(wrapper.findAll(".summary strong").map((node) => node.text())).toEqual(
    ["50.0%", "2", "1", "1"],
  );
  const groups = wrapper.findAll(".ranking-grid > section");
  expect(
    groups[0]!.findAll(".ranking-list li strong").map((node) => node.text()),
  ).toEqual(["Present employee", "100.0%", "Absent employee", "0.0%"]);
  expect(groups[1]!.findAll(".ranking-list li")[0]!.text()).toContain(
    "Absent employee",
  );
  expect(wrapper.get(".rankings-panel").text()).not.toContain("No schedule");
  expect(wrapper.get(".employee-table").text()).toContain(
    "Absent on all expected days",
  );
  wrapper.unmount();
});

test("holiday settings save through the approved member flow without changing an open snapshot", async () => {
  state.signedIn = state.member = true;
  state.report = {
    roster: [
      {
        code: "A",
        name: "Employee",
        base: "",
        office: "",
        weekdays: [true, false, false, false, false],
      },
    ],
    punches: [],
    issues: [],
    start: "2026-09-07",
    end: "2026-09-07",
    holidays: [],
    rulesVersion: 2,
  };
  const wrapper = mount(App);
  await flushPromises();
  await wrapper.get("select").setValue("test-report");
  await flushPromises();
  await wrapper.get('.holiday-form input[type="date"]').setValue("2026-09-07");
  await wrapper
    .get('.holiday-form input:not([type="date"])')
    .setValue("Company holiday");
  await wrapper.get(".holiday-form").trigger("submit");
  await flushPromises();
  expect(state.holidays).toEqual([
    { date: "2026-09-07", description: "Company holiday" },
  ]);
  expect(wrapper.findAll(".summary strong")[1]!.text()).toBe("1");
  expect(wrapper.get(".holiday-list").text()).toContain("Company holiday");
  expect(wrapper.text()).toContain("saved reports stay unchanged");
  wrapper.unmount();
});

test("missing holiday schema blocks new reports and uploads instead of treating holidays as empty", async () => {
  state.signedIn = state.member = true;
  state.holidayError = { code: "PGRST205", message: "Missing table" };
  const wrapper = mount(App);
  await flushPromises();
  expect(wrapper.text()).toContain("Install database migration 004");
  expect(
    wrapper
      .findAll('input[type="file"]')
      .every((node) => node.attributes("disabled") !== undefined),
  ).toBe(true);
  expect(
    wrapper.get(".holiday-form button").attributes("disabled"),
  ).toBeDefined();
  wrapper.unmount();
});

test("initial dashboard generates last week and uses persisted holidays", async () => {
  state.signedIn = state.member = true;
  state.rosters = [
    {
      id: 1,
      effective_from: "2020-01-01",
      rows: [
        {
          code: "A",
          name: "Employee",
          base: "",
          office: "",
          weekdays: [true, true, true, true, true],
        },
      ],
    },
  ];
  const { lastCompleteWeek } = await import("./attendance");
  const period = lastCompleteWeek();
  state.holidays = [{ date: period.start, description: "Holiday Monday" }];
  const wrapper = mount(App);
  await flushPromises();
  expect(
    wrapper
      .findAll(".reporting-controls input")
      .map((node) => (node.element as HTMLInputElement).value),
  ).toEqual([period.start, period.end]);
  expect(wrapper.findAll(".summary strong").map((node) => node.text())).toEqual(
    ["0.0%", "4", "0", "4"],
  );
  wrapper.unmount();
});
