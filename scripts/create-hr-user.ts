import { SQL } from "bun";
import { createClient } from "@supabase/supabase-js";
import { createInterface } from "node:readline/promises";

const url = process.env.VITE_SUPABASE_URL;
let adminKey =
  process.env.SUPABASE_SECRET_KEY ?? process.env.SUPABASE_SERVICE_ROLE_KEY;
const connection = process.env.DB_CONNECTION_STRING;
let email = process.env.HR_EMAIL?.trim().toLowerCase();
let password = process.env.HR_PASSWORD;

async function ask(question: string): Promise<string> {
  const prompt = createInterface({ input: process.stdin, output: process.stdout });
  try {
    return (await prompt.question(question)).trim();
  } finally {
    prompt.close();
  }
}

async function askHidden(question: string): Promise<string> {
  if (!process.stdin.isTTY || !process.stdin.setRawMode)
    throw new Error(
      "Interactive secret input needs a terminal. Set the value as an environment variable instead.",
    );

  process.stdout.write(question);
  process.stdin.setRawMode(true);
  process.stdin.resume();
  process.stdin.setEncoding("utf8");

  return new Promise((resolve, reject) => {
    let value = "";
    const finish = () => {
      process.stdin.off("data", onData);
      process.stdin.setRawMode(false);
      process.stdin.pause();
      process.stdout.write("\n");
    };
    const onData = (input: string) => {
      for (const character of input) {
        if (character === "\u0003") {
          finish();
          reject(new Error("Input cancelled."));
          return;
        }
        if (character === "\r" || character === "\n") {
          finish();
          resolve(value);
          return;
        }
        if (character === "\u007f") value = value.slice(0, -1);
        else if (character >= " ") value += character;
      }
    };
    process.stdin.on("data", onData);
  });
}

if (!url) throw new Error("VITE_SUPABASE_URL is missing.");
if (!connection) throw new Error("DB_CONNECTION_STRING is missing.");
email ||= (await ask("HR email: ")).toLowerCase();
password ||= await askHidden("HR password: ");
adminKey ||= await askHidden("Supabase secret key: ");
if (!email || !/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(email))
  throw new Error("HR_EMAIL must be a valid email address.");
if (!password || password.length < 8)
  throw new Error("HR_PASSWORD must contain at least 8 characters.");
if (!adminKey.startsWith("sb_secret_") && adminKey.split(".").length !== 3)
  throw new Error("Enter a valid Supabase secret or legacy service-role key.");

const admin = createClient(url, adminKey, {
  auth: { autoRefreshToken: false, persistSession: false },
});
const sql = new SQL(connection, { max: 1 });

try {
  const { data, error } = await admin.auth.admin.createUser({
    email,
    password,
    email_confirm: true,
  });
  if (error) throw new Error(`Supabase Auth rejected the user: ${error.message}`);

  try {
    await sql`
      insert into public.attendance_members (user_id)
      values (${data.user.id})
      on conflict (user_id) do nothing
    `;
  } catch {
    const cleanup = await admin.auth.admin.deleteUser(data.user.id);
    if (cleanup.error)
      throw new Error(
        `The Auth user was created with ID ${data.user.id}, but HR membership failed and automatic cleanup also failed.`,
      );
    throw new Error("HR membership failed, so the newly created Auth user was removed.");
  }

  console.log(`HR account created and approved: ${email}`);
  console.log(`User ID: ${data.user.id}`);
} finally {
  await sql.close();
}
