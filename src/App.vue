<script setup lang="ts">
import { computed, onMounted, onUnmounted, ref, watch } from "vue";
import { readSheet } from "read-excel-file/browser";
import {
  createReport,
  lastCompleteWeek,
  normalizeCode,
  parsePunches,
  parseRoster,
  planPunchImport,
  planRosterUpdate,
  reconcile,
  summarizeAttendance,
  type Dataset,
  type Holiday,
  type Punch,
  type RosterRow,
} from "./attendance";
import { supabase } from "./supabase";

const data = ref<Dataset | null>(null);
const rosterFile = ref<File | null>(null);
const punchFile = ref<File | null>(null);
const member = ref(false);
const effectiveFrom = ref("");
const rosters = ref<
  { id: number; effective_from: string; rows: RosterRow[] }[]
>([]);
const rosterPreview = ref<RosterRow[] | null>(null);
const punchPreview = ref<Punch[] | null>(null);
const rosterHash = ref("");
const punchHash = ref("");
const importSummary = ref({ added: 0, skipped: 0 });
const conflicts = ref<
  {
    code: string;
    date: string;
    existingFirst: string | null;
    existingLast: string | null;
    incomingFirst: string | null;
    incomingLast: string | null;
  }[]
>([]);
const importAudit = ref<{ id: number; action: string; created_at: string }[]>(
  [],
);
const initialPeriod = lastCompleteWeek();
const start = ref(initialPeriod.start);
const end = ref(initialPeriod.end);
const holidays = ref<Holiday[]>([]);
const holidaysReady = ref(false);
const holidayDate = ref("");
const holidayDescription = ref("");
const search = ref("");
const exceptionsOnly = ref(false);
const page = ref(1);
const pageSize = ref(10);
const busy = ref(false);
const message = ref("");
const email = ref("");
const password = ref("");
const userEmail = ref("");
const batchId = ref("");
const batches = ref<{ id: string; label: string }[]>([]);
const reviews = ref<Record<string, { reviewed: boolean; note: string }>>({});
const audit = ref<
  {
    id: number;
    action: string;
    employee_code: string | null;
    created_at: string;
  }[]
>([]);
const rows = computed(() => {
  if (!data.value) return [];
  try {
    return reconcile(data.value);
  } catch {
    return [];
  }
});
const filtered = computed(() =>
  rows.value.filter(
    (row) =>
      `${row.code} ${row.name}`
        .toLowerCase()
        .includes(search.value.trim().toLowerCase()) &&
      (!exceptionsOnly.value || row.missingDates.length > 0),
  ),
);
const visible = computed(() =>
  filtered.value.slice(
    (page.value - 1) * pageSize.value,
    page.value * pageSize.value,
  ),
);
const pageCount = computed(() =>
  Math.max(1, Math.ceil(filtered.value.length / pageSize.value)),
);
const missingCount = computed(
  () => rows.value.filter((row) => row.missingDates.length).length,
);
const compliance = computed(() => summarizeAttendance(rows.value));
const percent = (value: number | null) =>
  value === null ? "Not applicable" : `${value.toFixed(1)}%`;
const unknownPreviewCodes = computed(() => {
  const history = [...rosters.value]
    .sort(
      (a, b) => b.effective_from.localeCompare(a.effective_from) || b.id - a.id,
    )
    .map((version) => ({
      date: version.effective_from,
      codes: new Set(version.rows.map((row) => normalizeCode(row.code))),
    }));
  return [
    ...new Set(
      (punchPreview.value ?? [])
        .filter(
          (row) =>
            !history
              .find((version) => version.date <= row.date)
              ?.codes.has(normalizeCode(row.code)),
        )
        .map((row) => row.code),
    ),
  ];
});
const reportDatesChanged = computed(
  () =>
    !!data.value &&
    (data.value.start !== start.value || data.value.end !== end.value),
);
const rosterChanges = computed(() => {
  const baseline = [...rosters.value]
    .filter((version) => version.effective_from <= effectiveFrom.value)
    .sort(
      (a, b) => b.effective_from.localeCompare(a.effective_from) || b.id - a.id,
    )[0];
  return planRosterUpdate(baseline?.rows ?? [], rosterPreview.value ?? []);
});
watch([search, exceptionsOnly, data, pageSize], () => {
  page.value = 1;
});
const reviewedCount = computed(
  () => Object.values(reviews.value).filter((review) => review.reviewed).length,
);
const unmatched = computed(() => {
  if (!data.value) return 0;
  const codes = new Set(
    data.value.roster.map((row) => normalizeCode(row.code)),
  );
  return new Set(
    data.value.punches
      .filter((row) => !codes.has(normalizeCode(row.code)))
      .map((row) => normalizeCode(row.code)),
  ).size;
});
const rosterWithoutPunches = computed(() => {
  if (!data.value) return 0;
  const codes = new Set(
    data.value.punches.map((row) => normalizeCode(row.code)),
  );
  return data.value.roster.filter((row) => !codes.has(normalizeCode(row.code)))
    .length;
});

function selectFile(event: Event, type: "roster" | "punch") {
  const file = (event.target as HTMLInputElement).files?.[0] ?? null;
  if (type === "roster") rosterFile.value = file;
  else punchFile.value = file;
}

async function run(action: () => Promise<void>) {
  busy.value = true;
  message.value = "";
  try {
    await action();
  } catch (error) {
    message.value =
      error && typeof error === "object" && "message" in error
        ? String(error.message)
        : "The operation failed.";
  } finally {
    busy.value = false;
  }
}

async function fileHash(file: File) {
  const bytes = new Uint8Array(
    await crypto.subtle.digest("SHA-256", await file.arrayBuffer()),
  );
  return Array.from(bytes, (value) => value.toString(16).padStart(2, "0")).join(
    "",
  );
}

function requireMember() {
  if (!supabase || !userEmail.value || !member.value)
    throw new Error("Sign in with an approved HR account first.");
  return supabase;
}

function validateFile(file: File | null): asserts file is File {
  requireMember();
  if (!holidaysReady.value)
    throw new Error("Install database migration 004 before importing files.");
  if (
    !file ||
    !file.name.toLowerCase().endsWith(".xlsx") ||
    file.size > 10 * 1024 * 1024
  )
    throw new Error("Choose an XLSX file smaller than 10 MB.");
}

async function previewRoster() {
  await run(async () => {
    rosterPreview.value = null;
    validateFile(rosterFile.value);
    const parsed = parseRoster(await readSheet(rosterFile.value));
    if (parsed.issues.length) throw new Error(parsed.issues.join("\n"));
    if (parsed.roster.length > 20000)
      throw new Error("The roster can contain at most 20000 employees.");
    rosterHash.value = await fileHash(rosterFile.value);
    rosterPreview.value = parsed.roster;
    message.value =
      "Review the roster and choose its effective date. Updating creates a version; it does not delete history.";
  });
}

async function saveRoster() {
  await run(async () => {
    const client = requireMember();
    if (
      !holidaysReady.value ||
      !rosterPreview.value ||
      !effectiveFrom.value ||
      !rosterFile.value
    )
      throw new Error("Preview a roster and choose its effective date.");
    const { data: result, error } = await client.rpc("save_attendance_roster", {
      p_effective: effectiveFrom.value,
      p_hash: rosterHash.value,
      p_filename: rosterFile.value.name,
      p_rows: rosterPreview.value,
    });
    if (error) throw error;
    rosterPreview.value = null;
    await refreshWorkspace();
    data.value = null;
    batchId.value = "";
    message.value = result.duplicate
      ? "This roster was already saved for that effective date. No changes made."
      : "Roster version saved. It will be reused for future access-card imports.";
  });
}

async function readPunches(from: string, to: string) {
  const client = requireMember();
  const result: Punch[] = [];
  // Supabase caps responses; paginate so weekly/monthly imports do not lose rows.
  for (let offset = 0; ; offset += 1000) {
    const { data: page, error } = await client
      .from("attendance_punches")
      .select("employee_code,attendance_date,first_punch,last_punch")
      .gte("attendance_date", from)
      .lte("attendance_date", to)
      .order("attendance_date")
      .order("employee_code")
      .range(offset, offset + 999);
    if (error) throw error;
    result.push(
      ...(page ?? []).map((row) => ({
        code: row.employee_code,
        date: row.attendance_date,
        first: row.first_punch?.slice(0, 19) ?? null,
        last: row.last_punch?.slice(0, 19) ?? null,
      })),
    );
    if (!page || page.length < 1000) break;
  }
  return result;
}

async function previewPunches() {
  await run(async () => {
    punchPreview.value = null;
    conflicts.value = [];
    validateFile(punchFile.value);
    if (!rosters.value.length)
      throw new Error(
        "Save the roster once before uploading access-card data.",
      );
    const punches = parsePunches(await readSheet(punchFile.value));
    if (punches.length > 20000)
      throw new Error(
        "Split this upload into files of at most 20000 punch records.",
      );
    const dates = punches.map((row) => row.date).sort();
    start.value = dates[0]!;
    end.value = dates[dates.length - 1]!;
    const plan = planPunchImport(
      await readPunches(start.value, end.value),
      punches,
    );
    importSummary.value = { added: plan.added.length, skipped: plan.skipped };
    conflicts.value = plan.conflicts.map((row) => ({
      code: row.incoming.code,
      date: row.incoming.date,
      existingFirst: row.existing.first,
      existingLast: row.existing.last,
      incomingFirst: row.incoming.first,
      incomingLast: row.incoming.last,
    }));
    punchHash.value = await fileHash(punchFile.value);
    punchPreview.value = punches;
    message.value = plan.conflicts.length
      ? "Conflicting punches found. No records will be changed; resolve these rows before importing."
      : "Preview ready. Existing identical records will be skipped.";
  });
}

async function savePunches() {
  await run(async () => {
    const client = requireMember();
    if (
      !holidaysReady.value ||
      !punchPreview.value ||
      !punchFile.value ||
      conflicts.value.length
    )
      throw new Error("Preview a conflict-free access-card file first.");
    const { data: result, error } = await client.rpc(
      "import_attendance_punches",
      {
        p_hash: punchHash.value,
        p_filename: punchFile.value.name,
        p_rows: punchPreview.value,
      },
    );
    if (error) throw error;
    conflicts.value = result.conflicts;
    if (result.conflicts.length) {
      message.value =
        "Data changed since preview. Import blocked; resolve the displayed conflicts.";
      return;
    }
    punchPreview.value = null;
    await refreshWorkspace();
    data.value = null;
    batchId.value = "";
    message.value = result.duplicate
      ? "This file was already imported. No attendance records were changed."
      : `${result.added} new records saved; ${result.skipped} identical records skipped.`;
  });
}

async function refreshWorkspace() {
  if (!supabase || !userEmail.value) return;
  const { data: membership, error: memberError } = await supabase
    .from("attendance_members")
    .select("user_id")
    .limit(1);
  if (memberError) throw memberError;
  member.value = !!membership?.length;
  if (!member.value) {
    message.value =
      "This account needs HR membership. Ask the administrator to grant access.";
    return;
  }
  const rosterRows: typeof rosters.value = [];
  for (let offset = 0; ; offset += 1000) {
    const { data: page, error } = await supabase
      .from("attendance_rosters")
      .select("id,effective_from,rows")
      .order("id")
      .range(offset, offset + 999);
    if (error) throw error;
    rosterRows.push(...(page ?? []));
    if (!page || page.length < 1000) break;
  }
  const auditResult = await supabase
    .from("attendance_import_audit")
    .select("id,action,created_at")
    .order("id", { ascending: false })
    .limit(50);
  if (auditResult.error) throw auditResult.error;
  rosters.value = rosterRows;
  importAudit.value = auditResult.data ?? [];
  await refreshBatches();
  await refreshHolidays();
}

async function generateReport() {
  requireMember();
  if (!holidaysReady.value)
    throw new Error("Load holiday settings before generating a report.");
  const versions = [
    ...new Map(
      rosters.value.map((version) => [
        version.effective_from,
        {
          effectiveFrom: version.effective_from,
          roster: version.rows,
        },
      ]),
    ).values(),
  ].filter((version) => version.effectiveFrom <= end.value);
  const snapshot = createReport(
    versions,
    [],
    start.value,
    end.value,
    holidays.value,
  );
  snapshot.punches = await readPunches(start.value, end.value);
  data.value = snapshot;
  batchId.value = "";
  reviews.value = {};
  audit.value = [];
  message.value =
    "Report generated from saved roster history and punches. Save it to begin HR review.";
}

async function buildReport() {
  await run(generateReport);
}

async function showLastWeek() {
  const period = lastCompleteWeek();
  start.value = period.start;
  end.value = period.end;
  await buildReport();
}

async function loadInitialReport() {
  if (
    member.value &&
    holidaysReady.value &&
    rosters.value.some((version) => version.effective_from <= start.value)
  ) {
    await generateReport();
  }
}

async function refreshHolidays() {
  const client = requireMember();
  holidaysReady.value = false;
  const result: Holiday[] = [];
  for (let offset = 0; ; offset += 1000) {
    const { data: page, error } = await client
      .from("attendance_holidays")
      .select("date,description")
      .order("date")
      .range(offset, offset + 999);
    if (error) {
      if (error.code === "PGRST205" || error.code === "42P01")
        throw new Error(
          "Install database migration 004 before using holiday settings or generating new reports.",
        );
      throw error;
    }
    result.push(...(page ?? []));
    if (!page || page.length < 1000) break;
  }
  holidays.value = result;
  holidaysReady.value = true;
}

async function saveHoliday() {
  await run(async () => {
    const client = requireMember();
    if (!holidayDate.value || !holidayDescription.value.trim())
      throw new Error("Choose a holiday date and enter its description.");
    const { error } = await client
      .from("attendance_holidays")
      .insert({
        date: holidayDate.value,
        description: holidayDescription.value.trim(),
      });
    if (error) {
      if (error.code === "23505")
        throw new Error(
          "A holiday already exists on that date. Remove it first to change its description.",
        );
      throw error;
    }
    await refreshWorkspace();
    holidayDate.value = "";
    holidayDescription.value = "";
    message.value =
      "Holiday added. Generate a new report to apply it; saved reports stay unchanged.";
  });
}

async function removeHoliday(date: string) {
  if (
    !window.confirm(
      `Remove the holiday on ${date}? Saved reports will stay unchanged.`,
    )
  )
    return;
  await run(async () => {
    const client = requireMember();
    const { error } = await client
      .from("attendance_holidays")
      .delete()
      .eq("date", date);
    if (error) throw error;
    await refreshWorkspace();
    message.value =
      "Holiday removed. Generate a new report to apply the change.";
  });
}

async function refreshBatches() {
  if (!supabase || !userEmail.value) return;
  const { data: result, error } = await supabase
    .from("attendance_batches")
    .select("id,label")
    .order("created_at", { ascending: false })
    .limit(50);
  if (error) throw error;
  batches.value = result ?? [];
}

async function signIn() {
  await run(async () => {
    if (!supabase)
      throw new Error(
        "Configure the Supabase project URL and publishable key first.",
      );
    const { data: result, error } = await supabase.auth.signInWithPassword({
      email: email.value,
      password: password.value,
    });
    if (error) throw error;
    password.value = "";
    userEmail.value = result.user.email ?? "";
    await refreshWorkspace();
    await loadInitialReport();
  });
}

async function signOut() {
  await run(async () => {
    if (!supabase) return;
    const { error } = await supabase.auth.signOut();
    if (error) throw error;
    userEmail.value = "";
    member.value = false;
    rosters.value = [];
    holidays.value = [];
    holidaysReady.value = false;
    rosterPreview.value = null;
    punchPreview.value = null;
    conflicts.value = [];
    data.value = null;
    batchId.value = "";
    batches.value = [];
    reviews.value = {};
    audit.value = [];
  });
}

async function loadDetails() {
  if (!supabase) return;
  const reviewRows: {
    employee_code: string;
    reviewed: boolean;
    note: string;
  }[] = [];
  for (let offset = 0; ; offset += 1000) {
    const { data: page, error } = await supabase
      .from("attendance_reviews")
      .select("employee_code,reviewed,note")
      .eq("batch_id", batchId.value)
      .order("employee_code")
      .range(offset, offset + 999);
    if (error) throw error;
    reviewRows.push(...(page ?? []));
    if (!page || page.length < 1000) break;
  }
  const auditResult = await supabase
    .from("attendance_audit")
    .select("id,action,employee_code,created_at")
    .eq("batch_id", batchId.value)
    .order("created_at", { ascending: false })
    .limit(100);
  if (auditResult.error) throw auditResult.error;
  reviews.value = Object.fromEntries(
    reviewRows.map((row) => [
      row.employee_code,
      { reviewed: row.reviewed, note: row.note },
    ]),
  );
  audit.value = auditResult.data ?? [];
}

async function saveBatch() {
  await run(async () => {
    requireMember();
    if (!supabase || !data.value || !userEmail.value)
      throw new Error("Sign in to save this batch.");
    if (start.value !== data.value.start || end.value !== data.value.end)
      throw new Error("Regenerate the report after changing its period.");
    if (data.value.issues.length)
      throw new Error(
        "Resolve duplicate roster codes in the source spreadsheet and import again.",
      );
    reconcile({ ...data.value, start: start.value, end: end.value });
    const snapshot = data.value;
    const { data: result, error } = await supabase
      .from("attendance_batches")
      .insert({
        label: `${start.value} to ${end.value}`,
        dataset: snapshot,
      })
      .select("id")
      .single();
    if (error) throw error;
    batchId.value = result.id;
    data.value = snapshot;
    await refreshBatches();
    await loadDetails();
    message.value = "Batch saved. HR reviews now persist in Supabase.";
  });
}

async function loadBatch(event: Event) {
  const select = event.target as HTMLSelectElement;
  const id = select.value;
  select.value = batchId.value;
  if (!id) return;
  await run(async () => {
    requireMember();
    if (!supabase) return;
    const { data: result, error } = await supabase
      .from("attendance_batches")
      .select("dataset")
      .eq("id", id)
      .single();
    if (error) throw error;
    const snapshot = result.dataset as Dataset;
    snapshot.rulesVersion ??= 1;
    reconcile(snapshot);
    data.value = snapshot;
    start.value = snapshot.start;
    end.value = snapshot.end;
    batchId.value = id;
    await loadDetails();
    if (snapshot.rulesVersion < 2)
      message.value =
        "This older report retains its original code matching and has no holiday snapshot. Generate a new report to apply normalized codes and current holiday settings.";
  });
}

async function toggleReview(code: string) {
  await run(async () => {
    requireMember();
    if (reportDatesChanged.value)
      throw new Error(
        "Generate or reopen a report for the selected dates before reviewing.",
      );
    if (!supabase || !batchId.value)
      throw new Error("Save a batch before reviewing it.");
    const previous = reviews.value[code];
    const { error } = await supabase.from("attendance_reviews").upsert({
      batch_id: batchId.value,
      employee_code: code,
      reviewed: !previous?.reviewed,
      note: previous?.note ?? "",
    });
    if (error) throw error;
    await loadDetails();
  });
}

const subscription = supabase?.auth.onAuthStateChange((_event, session) => {
  userEmail.value = session?.user.email ?? "";
  if (!session) {
    member.value = false;
    rosters.value = [];
    holidays.value = [];
    holidaysReady.value = false;
    rosterPreview.value = null;
    punchPreview.value = null;
    rosterFile.value = null;
    punchFile.value = null;
    conflicts.value = [];
    importAudit.value = [];
    data.value = null;
    batchId.value = "";
    batches.value = [];
    reviews.value = {};
    audit.value = [];
  }
}).data.subscription;
onMounted(() => {
  void run(async () => {
    if (!supabase) return;
    const { data: result, error } = await supabase.auth.getSession();
    if (error) throw error;
    userEmail.value = result.session?.user.email ?? "";
    await refreshWorkspace();
    await loadInitialReport();
  });
});
onUnmounted(() => subscription?.unsubscribe());
</script>

<template>
  <svg
    class="icon-definitions"
    aria-hidden="true"
    xmlns="http://www.w3.org/2000/svg"
  >
    <symbol id="i-grid" viewBox="0 0 24 24">
      <rect x="3" y="3" width="7" height="7" rx="2" />
      <rect x="14" y="3" width="7" height="7" rx="2" />
      <rect x="3" y="14" width="7" height="7" rx="2" />
      <rect x="14" y="14" width="7" height="7" rx="2" />
    </symbol>
    <symbol id="i-calendar" viewBox="0 0 24 24">
      <rect x="3" y="5" width="18" height="16" rx="3" />
      <path d="M7 3v4m10-4v4M3 11h18m-13 5 3 3 5-5" />
    </symbol>
    <symbol id="i-users" viewBox="0 0 24 24">
      <circle cx="9" cy="8" r="3" />
      <path
        d="M3 21v-3a6 6 0 0 1 12 0v3m1-17a3 3 0 0 1 0 6m3 11v-3a6 6 0 0 0-3-5"
      />
    </symbol>
    <symbol id="i-upload" viewBox="0 0 24 24">
      <path
        d="M12 16V3m-5 5 5-5 5 5M4 15v5a1 1 0 0 0 1 1h14a1 1 0 0 0 1-1v-5"
      />
    </symbol>
    <symbol id="i-clock" viewBox="0 0 24 24">
      <circle cx="12" cy="12" r="9" />
      <path d="M12 7v5l3 2" />
    </symbol>
    <symbol id="i-check" viewBox="0 0 24 24">
      <path d="m5 12 4 4L19 6" />
    </symbol>
    <symbol id="i-arrow" viewBox="0 0 24 24">
      <path d="M5 12h14m-6-6 6 6-6 6" />
    </symbol>
    <symbol id="i-search" viewBox="0 0 24 24">
      <circle cx="10" cy="10" r="6" />
      <path d="m15 15 5 5" />
    </symbol>
  </svg>

  <div v-if="!userEmail || !member" class="auth-layout">
    <section class="auth-story">
      <a class="brand" href="#"
        ><svg class="icon"><use href="#i-calendar" /></svg>TCG Digital<span
          class="brand-suffix"
          >HR workspace</span
        ></a
      >
      <div class="auth-intro">
        <h1>The office day,<br />on record.</h1>
        <p>
          Match your employee roster with access-card records, review missing
          punches, and keep a history of HR decisions.
        </p>
        <div class="register-motif" aria-hidden="true">
          <div class="register-tab">Attendance register</div>
          <div class="register-paper">
            <div class="register-columns">
              <span>Employee</span><span>Mon</span><span>Tue</span
              ><span>Wed</span><span>Thu</span><span>Fri</span>
            </div>
            <div v-for="row in 4" :key="row" class="register-line">
              <span class="register-name"></span
              ><span
                v-for="day in 5"
                :key="day"
                class="register-cell"
                :class="{ punched: (row + day) % 3 !== 0 }"
              ></span>
            </div>
            <div class="register-binding"></div>
          </div>
        </div>
      </div>
    </section>
    <main class="auth-main">
      <div class="auth-card">
        <h2>{{ userEmail ? "Workspace access" : "Sign in" }}</h2>
        <p>
          {{
            userEmail
              ? busy
                ? "Checking your workspace access…"
                : "Your account needs HR approval to continue."
              : "Sign in to manage your team’s attendance."
          }}
        </p>
        <div v-if="message" class="notice" role="status">{{ message }}</div>
        <p v-if="!supabase" class="notice">
          Configure Supabase to sign in. Spreadsheet uploads require an approved
          HR account.
        </p>
        <form
          v-else-if="!userEmail"
          class="login-form"
          @submit.prevent="signIn"
        >
          <label
            >Email address<input
              v-model="email"
              type="email"
              autocomplete="username"
              placeholder="you@company.com"
              required
          /></label>
          <label
            >Password<input
              v-model="password"
              type="password"
              autocomplete="current-password"
              placeholder="Enter your password"
              required
          /></label>
          <button class="primary" :disabled="busy">
            {{ busy ? "Please wait…" : "Sign in"
            }}<svg class="icon"><use href="#i-arrow" /></svg>
          </button>
        </form>
        <div v-else class="account-pending">
          <span>{{ userEmail }}</span
          ><button :disabled="busy" @click="signOut">Sign out</button>
        </div>
        <div class="login-footnote">
          <span class="status-dot"></span>Access is limited to approved HR
          accounts.
        </div>
      </div>
    </main>
  </div>

  <div v-else class="workspace">
    <header class="workbook-header">
      <a class="brand" href="#overview"
        ><svg class="icon"><use href="#i-calendar" /></svg>TCG Digital<span
          class="brand-suffix"
          >Kolkata workspace</span
        ></a
      >
      <div class="account">
        <span class="account-avatar">{{
          userEmail.charAt(0).toUpperCase()
        }}</span
        ><span class="account-email">{{ userEmail }}</span
        ><button class="text-button" :disabled="busy" @click="signOut">
          Sign out
        </button>
      </div>
    </header>
    <nav class="workbook-tabs" aria-label="Workspace navigation">
      <a class="nav-current" href="#overview">Dashboard</a
      ><a href="#roster">Employee roster</a><a href="#imports">Punch imports</a
      ><a href="#holidays">Holiday settings</a
      ><a href="#activity">Activity history</a>
    </nav>

    <div class="workspace-body">
      <main id="overview" class="dashboard">
        <div class="page-heading">
          <div>
            <h1>TCG Attendance Reconciliation</h1>
            <p>Office-day compliance, missing punches, and HR decisions.</p>
          </div>
          <a class="button" href="#imports"
            ><svg class="icon"><use href="#i-upload" /></svg>Import punches</a
          >
        </div>
        <div v-if="message" class="notice" role="status">{{ message }}</div>

        <section class="panel reporting-panel" aria-labelledby="period-heading">
          <div class="panel-heading">
            <div>
              <h2 id="period-heading">Reporting period</h2>
              <p>Choose your dates or open a previously saved report.</p>
            </div>
            <div class="period-actions">
              <span v-if="batchId" class="badge green">Saved report</span
              ><button
                :disabled="busy || !rosters.length || !holidaysReady"
                @click="showLastWeek"
              >
                Last week
              </button>
            </div>
          </div>
          <div class="reporting-controls">
            <label
              >From<input v-model="start" type="date" :disabled="busy" /></label
            ><label
              >To<input v-model="end" type="date" :disabled="busy" /></label
            ><button
              class="primary"
              :disabled="
                busy || !start || !end || !rosters.length || !holidaysReady
              "
              @click="buildReport"
            >
              Generate report</button
            ><label class="saved-report"
              >Saved reports<select
                :value="batchId"
                :disabled="busy"
                @change="loadBatch"
              >
                <option value="">Select a saved report</option>
                <option
                  v-for="batch in batches"
                  :key="batch.id"
                  :value="batch.id"
                >
                  {{ batch.label }}
                </option>
              </select></label
            >
          </div>
          <div v-if="data" class="report-footer">
            <p>
              Viewing <strong>{{ data.start }} — {{ data.end }}</strong
              ><span v-if="start !== data.start || end !== data.end">
                · Generate again to apply the new dates.</span
              >
            </p>
            <button
              :disabled="
                busy || !!batchId || start !== data.start || end !== data.end
              "
              @click="saveBatch"
            >
              {{ batchId ? "Report saved" : "Save report for review" }}
            </button>
          </div>
        </section>

        <section class="summary" aria-label="Compliance summary">
          <div>
            <strong>{{
              data
                ? compliance.compliance === null
                  ? "N/A"
                  : percent(compliance.compliance)
                : "—"
            }}</strong
            ><span>Overall compliance</span>
          </div>
          <div>
            <strong>{{ data ? compliance.expected : "—" }}</strong
            ><span>Expected days</span>
          </div>
          <div>
            <strong>{{ data ? compliance.present : "—" }}</strong
            ><span>Present days</span>
          </div>
          <div class="attention-count">
            <strong>{{ data ? compliance.absent : "—" }}</strong
            ><span>Absent days</span>
          </div>
        </section>

        <section
          v-if="data"
          class="panel rankings-panel"
          aria-labelledby="rankings-heading"
        >
          <div class="panel-heading">
            <div>
              <h2 id="rankings-heading">Employee compliance</h2>
              <p>
                Ranked by present ÷ expected days. Equal percentages share a
                rank; employee code orders ties.
              </p>
            </div>
          </div>
          <div
            v-if="compliance.expected"
            class="attendance-split"
            role="img"
            :aria-label="`${compliance.present} present and ${compliance.absent} absent out of ${compliance.expected} expected employee-days`"
          >
            <span :style="{ width: `${compliance.compliance}%` }"></span>
          </div>
          <div v-if="compliance.expected" class="split-legend">
            <span
              ><i class="present-key" aria-hidden="true"></i
              >{{ compliance.present }} present days</span
            ><span
              ><i class="absent-key" aria-hidden="true"></i
              >{{ compliance.absent }} absent days</span
            >
          </div>
          <p class="ranking-note">
            Employees with no expected days are not ranked. Counts exclude
            weekends and the report’s holidays.
          </p>
          <div class="ranking-grid">
            <section
              v-for="group in [
                { title: 'Top 5 compliance', entries: compliance.best },
                { title: 'Bottom 5 compliance', entries: compliance.worst },
              ]"
              :key="group.title"
            >
              <h3>{{ group.title }}</h3>
              <ul class="ranking-list">
                <li v-for="employee in group.entries" :key="employee.code">
                  <span
                    class="rank-number"
                    :aria-label="`Rank ${employee.rank}`"
                    >{{ employee.rank }}</span
                  >
                  <div>
                    <strong>{{ employee.name }}</strong
                    ><small
                      >{{ employee.code }} · {{ employee.recorded }} /
                      {{ employee.scheduled }} days</small
                    >
                  </div>
                  <strong class="ranking-percent">{{
                    percent(employee.compliance)
                  }}</strong>
                </li>
              </ul>
              <p v-if="!group.entries.length">
                No expected days in this period.
              </p>
            </section>
          </div>
        </section>

        <section class="panel records-panel" aria-labelledby="records-heading">
          <div class="panel-heading">
            <div>
              <h2 id="records-heading">
                Employee attendance<span v-if="data" class="count-chip">{{
                  rows.length
                }}</span>
              </h2>
              <p>
                Present on any valid punch; no minimum hours.
                {{
                  data
                    ? `${missingCount} employees need attention · ${reviewedCount} reviewed by HR.`
                    : "Generate a report to see findings."
                }}
              </p>
            </div>
            <span v-if="data" class="badge">{{
              batchId ? "Ready for review" : "Report preview"
            }}</span>
          </div>
          <template v-if="data">
            <div class="table-toolbar">
              <label class="search-field"
                ><span class="sr-only">Search employees</span
                ><svg class="icon"><use href="#i-search" /></svg
                ><input
                  v-model="search"
                  type="search"
                  placeholder="Search name or employee code" /></label
              ><label class="checkbox-label"
                ><input v-model="exceptionsOnly" type="checkbox" />Needs
                attention only</label
              >
            </div>
            <p class="mobile-table-note">
              Scroll sideways to see punch findings and review controls.
            </p>
            <div class="table-scroll">
              <table class="employee-table">
                <thead>
                  <tr>
                    <th>Employee</th>
                    <th>Scheduled days</th>
                    <th>Recorded days</th>
                    <th>Compliance</th>
                    <th>Attendance finding</th>
                    <th>HR review</th>
                  </tr>
                </thead>
                <tbody>
                  <tr v-for="employee in visible" :key="employee.code">
                    <td>
                      <div class="employee-identity">
                        <span class="employee-avatar">{{
                          employee.name.charAt(0).toUpperCase()
                        }}</span>
                        <div>
                          <strong>{{ employee.name }}</strong
                          ><small>{{ employee.code }}</small>
                        </div>
                      </div>
                    </td>
                    <td class="numeric">{{ employee.scheduled }}</td>
                    <td class="numeric">{{ employee.recorded }}</td>
                    <td class="numeric">{{ percent(employee.compliance) }}</td>
                    <td>
                      <details
                        v-if="employee.missingDates.length"
                        class="finding-details"
                      >
                        <summary class="badge amber">
                          <span class="status-dot"></span
                          >{{
                            employee.recorded === 0
                              ? "Absent on all expected days · "
                              : ""
                          }}{{ employee.missingDates.length }} missed
                          {{
                            employee.missingDates.length === 1 ? "day" : "days"
                          }}
                        </summary>
                        <div class="missing-dates">
                          {{ employee.missingDates.join(", ") }}
                        </div>
                      </details>
                      <span
                        v-else
                        class="badge"
                        :class="employee.scheduled ? 'green' : ''"
                        >{{
                          employee.scheduled
                            ? "All days recorded"
                            : "Not scheduled"
                        }}</span
                      >
                    </td>
                    <td>
                      <button
                        class="review-button"
                        :disabled="busy || !batchId || reportDatesChanged"
                        :aria-pressed="!!reviews[employee.code]?.reviewed"
                        @click="toggleReview(employee.code)"
                      >
                        <svg
                          v-if="reviews[employee.code]?.reviewed"
                          class="icon"
                        >
                          <use href="#i-check" /></svg
                        >{{
                          reviews[employee.code]?.reviewed
                            ? "Reviewed · Undo"
                            : "Mark reviewed"
                        }}
                      </button>
                    </td>
                  </tr>
                  <tr v-if="!visible.length">
                    <td colspan="6" class="table-empty">
                      No employees match your filters.
                    </td>
                  </tr>
                </tbody>
              </table>
            </div>
            <div class="table-footer">
              <span
                >{{ filtered.length ? (page - 1) * pageSize + 1 : 0 }}–{{
                  Math.min(page * pageSize, filtered.length)
                }}
                of {{ filtered.length }} employees</span
              >
              <div class="pagination">
                <label class="page-size"
                  ><span class="sr-only">Rows per page</span
                  ><select v-model.number="pageSize" aria-label="Rows per page">
                    <option :value="10">10 per page</option>
                    <option :value="25">25 per page</option>
                    <option :value="50">50 per page</option>
                  </select></label
                >
                <button
                  aria-label="Previous page"
                  :disabled="page === 1"
                  @click="page--"
                >
                  ←</button
                ><span>Page {{ page }} of {{ pageCount }}</span
                ><button
                  aria-label="Next page"
                  :disabled="page >= pageCount"
                  @click="page++"
                >
                  →
                </button>
              </div>
            </div>
            <div class="data-note">
              <span class="status-dot"></span>Missing punches need HR review;
              holidays and weekends are excluded. Individual leave is not
              accounted for.<span v-if="unmatched || rosterWithoutPunches">
                {{ unmatched }} unmatched access-card employees ·
                {{ rosterWithoutPunches }} roster employees without
                punches.</span
              >
            </div>
          </template>
          <div v-else class="empty-state">
            <span class="empty-icon"
              ><svg class="icon"><use href="#i-calendar" /></svg
            ></span>
            <h3>
              {{
                rosters.length
                  ? "Generate an attendance report"
                  : "Start with your employee roster"
              }}
            </h3>
            <p>
              {{
                rosters.length
                  ? "Import access-card data, then choose a reporting period above."
                  : "Upload a roster with scheduled weekdays. Add access-card records next, then generate your first report."
              }}
            </p>
            <a :href="rosters.length ? '#imports' : '#roster'" class="button">{{
              rosters.length ? "Go to imports" : "Upload roster"
            }}</a>
          </div>
        </section>

        <div class="section-heading">
          <h2>Source records</h2>
          <span class="muted">Changes are saved only after approval.</span>
        </div>
        <div class="import-grid">
          <section id="roster" class="panel import-panel">
            <div class="panel-heading">
              <span class="card-icon blue"
                ><svg class="icon"><use href="#i-users" /></svg></span
              ><span class="badge" :class="rosters.length ? 'green' : ''">{{
                rosters.length
                  ? `${rosters.length} saved versions`
                  : "One-time setup"
              }}</span>
            </div>
            <h2>Employee roster</h2>
            <p>
              Your team and their scheduled weekdays. Upload once, update when
              schedules change.
            </p>
            <details
              :open="!rosters.length || !!rosterPreview"
              class="upload-details"
            >
              <summary>
                {{ rosters.length ? "Update roster" : "Add your first roster" }}
              </summary>
              <label class="file-upload"
                ><span class="upload-label"
                  ><svg class="icon"><use href="#i-upload" /></svg>Choose roster
                  spreadsheet</span
                ><small>XLSX · Up to 10 MB</small
                ><input
                  type="file"
                  accept=".xlsx"
                  :disabled="busy || !holidaysReady"
                  @change="
                    selectFile($event, 'roster');
                    rosterPreview = null;
                  "
              /></label>
              <button
                class="full-width"
                :disabled="busy || !rosterFile || !holidaysReady"
                @click="previewRoster"
              >
                Preview roster
              </button>
            </details>
            <div v-if="rosterPreview" class="preview-box">
              <span class="badge blue"
                >{{ rosterPreview.length }} employees found</span
              >
              <p>
                This replaces the roster from the chosen date, including removed
                employees. Earlier versions stay available.
              </p>
              <label
                >Effective from<input
                  v-model="effectiveFrom"
                  type="date"
                  :disabled="busy"
                  required
              /></label>
              <p v-if="effectiveFrom" class="roster-change-summary">
                {{ rosterChanges.added.length }} added,
                {{ rosterChanges.changed.length }} changed,
                {{ rosterChanges.removed.length }} removed compared with the
                roster effective on {{ effectiveFrom }}.
              </p>
              <button
                class="primary full-width"
                :disabled="busy || !effectiveFrom || !holidaysReady"
                @click="saveRoster"
              >
                Approve roster version
              </button>
              <details class="roster-preview">
                <summary>View employee preview</summary>
                <div class="table-scroll">
                  <table>
                    <thead>
                      <tr>
                        <th>Code</th>
                        <th>Name</th>
                        <th>Office</th>
                        <th>Scheduled weekdays</th>
                      </tr>
                    </thead>
                    <tbody>
                      <tr v-for="row in rosterPreview" :key="row.code">
                        <td>{{ row.code }}</td>
                        <td>{{ row.name }}</td>
                        <td>{{ row.office }}</td>
                        <td>
                          {{
                            row.weekdays
                              .map((yes, index) =>
                                yes
                                  ? ["Mon", "Tue", "Wed", "Thu", "Fri"][index]
                                  : "",
                              )
                              .filter(Boolean)
                              .join(", ") || "None"
                          }}
                        </td>
                      </tr>
                    </tbody>
                  </table>
                </div>
              </details>
            </div>
          </section>
          <section id="imports" class="panel import-panel">
            <div class="panel-heading">
              <span class="card-icon green"
                ><svg class="icon"><use href="#i-upload" /></svg></span
              ><span class="badge">Daily / weekly / monthly</span>
            </div>
            <h2>Access-card uploads</h2>
            <p>
              Add your latest punch records. Existing identical records are
              automatically skipped.
            </p>
            <label
              class="file-upload"
              :class="{ 'upload-disabled': !rosters.length }"
              ><span class="upload-label"
                ><svg class="icon"><use href="#i-upload" /></svg>Choose
                access-card spreadsheet</span
              ><small>{{
                rosters.length
                  ? "XLSX · Up to 10 MB"
                  : "Save your roster first to enable uploads"
              }}</small
              ><input
                type="file"
                accept=".xlsx"
                :disabled="busy || !rosters.length || !holidaysReady"
                @change="
                  selectFile($event, 'punch');
                  punchPreview = null;
                  conflicts = [];
                " /></label
            ><button
              class="full-width"
              :disabled="
                busy || !punchFile || !rosters.length || !holidaysReady
              "
              @click="previewPunches"
            >
              Preview punches
            </button>
            <div v-if="punchPreview" class="preview-box">
              <div class="import-counts">
                <span
                  ><strong>{{ importSummary.added }}</strong
                  >New</span
                ><span
                  ><strong>{{ importSummary.skipped }}</strong
                  >Skipped</span
                ><span
                  ><strong>{{ conflicts.length }}</strong
                  >Conflicts</span
                >
              </div>
              <p>
                {{ punchPreview.length }} employee-day records · {{ start }} to
                {{ end }}. {{ unknownPreviewCodes.length }} codes have no
                matching roster on their attendance dates and are excluded from
                compliance.
              </p>
              <details v-if="unknownPreviewCodes.length">
                <summary>View unknown employee codes</summary>
                <p>{{ unknownPreviewCodes.join(", ") }}</p>
              </details>
              <button
                class="primary full-width"
                :disabled="busy || !!conflicts.length || !holidaysReady"
                @click="savePunches"
              >
                Approve punch import
              </button>
            </div>
            <div v-if="conflicts.length" class="conflict-box">
              <h3>Resolve conflicts before importing</h3>
              <p>No records will be overwritten.</p>
              <div class="table-scroll">
                <table>
                  <thead>
                    <tr>
                      <th>Employee / date</th>
                      <th>Saved</th>
                      <th>Incoming</th>
                    </tr>
                  </thead>
                  <tbody>
                    <tr
                      v-for="row in conflicts"
                      :key="`${row.code}/${row.date}`"
                    >
                      <td>
                        {{ row.code }}<small>{{ row.date }}</small>
                      </td>
                      <td>
                        {{ row.existingFirst ?? "No first punch"
                        }}<small>{{
                          row.existingLast ?? "No end punch"
                        }}</small>
                      </td>
                      <td>
                        {{ row.incomingFirst ?? "No first punch"
                        }}<small>{{
                          row.incomingLast ?? "No end punch"
                        }}</small>
                      </td>
                    </tr>
                  </tbody>
                </table>
              </div>
            </div>
          </section>
        </div>

        <section id="holidays" class="panel" aria-labelledby="holidays-heading">
          <div class="panel-heading">
            <div>
              <h2 id="holidays-heading">Holiday settings</h2>
              <p>
                Holidays are not expected office days. Changes apply when you
                generate a new report.
              </p>
            </div>
          </div>
          <form class="holiday-form" @submit.prevent="saveHoliday">
            <label
              >Holiday date<input
                v-model="holidayDate"
                type="date"
                required
                :disabled="busy || !holidaysReady" /></label
            ><label
              >Description<input
                v-model="holidayDescription"
                maxlength="200"
                placeholder="e.g. Company holiday"
                required
                :disabled="busy || !holidaysReady" /></label
            ><button class="primary" :disabled="busy || !holidaysReady">
              Add holiday
            </button>
          </form>
          <ul v-if="holidays.length" class="holiday-list">
            <li v-for="holiday in holidays" :key="holiday.date">
              <time :datetime="holiday.date">{{ holiday.date }}</time
              ><span>{{ holiday.description }}</span
              ><button
                :disabled="busy"
                :aria-label="`Remove holiday on ${holiday.date}`"
                @click="removeHoliday(holiday.date)"
              >
                Remove
              </button>
            </li>
          </ul>
          <p v-else class="ranking-note">
            {{
              holidaysReady
                ? "No holidays added yet. Add dates before generating reports."
                : "Holiday settings are unavailable until database migration 004 is installed."
            }}
          </p>
        </section>

        <section id="activity" class="panel activity-panel">
          <div class="panel-heading">
            <div>
              <h2>Workspace activity</h2>
              <p>A record of your imports and approvals.</p>
            </div>
            <svg class="icon muted"><use href="#i-clock" /></svg>
          </div>
          <ul v-if="importAudit.length" class="activity-list">
            <li v-for="event in importAudit" :key="event.id">
              <span class="activity-icon"
                ><svg class="icon"><use href="#i-upload" /></svg
              ></span>
              <div>
                <strong>{{ event.action.replaceAll("_", " ") }}</strong
                ><small>{{
                  new Date(event.created_at).toLocaleString()
                }}</small>
              </div>
            </li>
          </ul>
          <p v-else class="activity-empty">
            No activity yet. Approved imports and reviews will appear here.
          </p>
          <details v-if="batchId" class="review-audit">
            <summary>Review activity for this report</summary>
            <ul class="activity-list">
              <li v-for="event in audit" :key="event.id">
                <span class="activity-icon"
                  ><svg class="icon"><use href="#i-check" /></svg
                ></span>
                <div>
                  <strong
                    >{{ event.action.replaceAll("_", " ") }}
                    <span v-if="event.employee_code"
                      >· {{ event.employee_code }}</span
                    ></strong
                  ><small>{{
                    new Date(event.created_at).toLocaleString()
                  }}</small>
                </div>
              </li>
            </ul>
          </details>
        </section>
        <footer class="dashboard-footer">
          <span>Attendance workspace</span><span>Kolkata</span>
        </footer>
      </main>
    </div>
  </div>
</template>
