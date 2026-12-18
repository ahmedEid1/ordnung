/**
 * The real app (`ordnung serve`) with a fake Claude: a letter you add is read, a letter's date reaches the
 * calendar file, and a letter deleted for good is gone — what the demo can't show (it reads only its
 * recorded letters). The fake answers with the demo's recorded reading of the bank's fee increase
 * (e2e/global-setup.ts); the tests share one letter, so they run in order.
 *
 * The calendar file's letter is one of its own (`e2e/fixtures/calendar-letter.json`, made up), its deadline about
 * two weeks ahead of the day the test runs (helpers.ts, `datedLetter`): the bank's dates are fixed, and once they lie
 * more than two weeks before the day the letter is added, they are history, which the calendar file leaves out.
 *
 * An e-mail saved from Outlook (`e2e/fixtures/outlook-bill.msg`, fictional, made by
 * `scripts/make_msg_fixture.py`) comes in as an e-mail with its attached bill as a letter of its own, though its
 * first kilobyte holds the bill's PDF, which intake alone took for a PDF. It is added privately (nothing goes to
 * the fake Claude) and deleted at the end.
 */
import { readFileSync, writeFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";
import type { Page } from "@playwright/test";
import { FAKE_CLAUDE_SCENARIO, REAL_DATA_DIR, REAL_LETTER } from "./env";
import { apiGet, apiSend, datedLetter, expect, letterDetail, open, READ, resetRealApp, shownAs, test, type Letter } from "./helpers";

const FILE = "19_bank_preisaenderung.pdf";
const FIXTURES = join(dirname(fileURLToPath(import.meta.url)), "fixtures");
const OUTLOOK_FILE = join(FIXTURES, "outlook-bill.msg");

/** A made-up letter and the fake Claude's reading of it, its dates filled in from today. */
interface DatedFixture {
  filename: string;
  letter: string[];
  reading: { items: { title: string }[] };
}

test.describe.configure({ mode: "serial" });
// first, the real app as the specs share it, whatever an earlier spec left behind (a test that timed out never
// puts things back): the persona's name, no household, and no letter from the bank's file
test.beforeAll(() => resetRealApp());

/** The uploaded letter, once the API lists it as read (it is read in the background). */
async function readLetter(page: Page, file = FILE): Promise<Letter & { status: string }> {
  let found: (Letter & { status: string }) | undefined;
  await expect
    .poll(
      async () => {
        found = (await apiGet<(Letter & { status: string })[]>(page, "/api/documents")).find((d) => d.filename === file);
        return found?.status;
      },
      { message: `${file} is read`, timeout: 30_000 },
    )
    .toBe("processed");
  return found!;
}

test("a letter you add is read by Claude", async ({ page }) => {
  await open(page, "/inbox", "Inbox");
  await page.locator("input[type=file][multiple]").first().setInputFiles(REAL_LETTER);
  const dialog = page.getByRole("dialog", { name: "Add this letter?" });
  await dialog.getByRole("button", { name: "Add letter" }).click();
  await expect(dialog).toBeHidden();

  const letter = await readLetter(page);
  const calls = readFileSync(`${REAL_DATA_DIR}-claude-calls.jsonl`, "utf8").trim().split("\n");
  expect(calls.length, "the letter went to the claude CLI").toBeGreaterThan(0);

  const { title, items } = await letterDetail(page, letter.id);
  await open(page, `/documents/${letter.id}`, shownAs(title));
  const consent = items.find((item) => item.due_date === "2026-11-30");
  expect(consent, `a to-do due 30 Nov 2026 (the letter has ${items.map((i) => `“${i.title}” ${i.due_date}`).join(", ")})`).toBeTruthy();
  await expect(page.getByRole("main").getByText(shownAs(consent!.title)).first()).toBeVisible();
});

test("a letter's date is in the calendar file", async ({ page }) => {
  const letter = datedLetter<DatedFixture>(join(FIXTURES, "calendar-letter.json"));
  const title = letter.reading.items[0]!.title;
  const scenario = readFileSync(FAKE_CLAUDE_SCENARIO, "utf8");
  const { log } = JSON.parse(scenario) as { log: string };
  // the fake Claude's answer for this letter, as the `result` event of Claude Code's stream-json
  const result = { type: "result", subtype: "success", is_error: false, result: "", num_turns: 1, structured_output: letter.reading };
  writeFileSync(FAKE_CLAUDE_SCENARIO, JSON.stringify({ log, calls: [{ lines: [JSON.stringify(result)] }] }));
  try {
    const upload = await page.request.post("/api/documents", {
      headers: { "X-Ordnung-Client": "web" },
      multipart: { files: { name: letter.filename, mimeType: "text/plain", buffer: Buffer.from(letter.letter.join("\n"), "utf8") }, combine: "false" },
    });
    expect(upload.status(), await upload.text()).toBe(201);
    const { items } = await letterDetail(page, (await readLetter(page, letter.filename)).id);
    const due = items.find((item) => item.title === title)?.due_date;
    expect(due, `the deadline was read (the letter has ${items.map((i) => `“${i.title}” ${i.due_date}`).join(", ")})`).toBeTruthy();

    await open(page, "/timeline", "Timeline");
    const [download] = await Promise.all([
      page.waitForEvent("download"),
      page.getByRole("button", { name: "Add your dates to your calendar" }).click(),
    ]);
    expect(download.suggestedFilename()).toBe("ordnung.ics");
    // its long lines unfolded (RFC 5545 folds them at 75 octets)
    const ics = readFileSync(await download.path(), "utf8").replace(/\r?\n[ \t]/g, "");
    expect(ics).toMatch(/^BEGIN:VCALENDAR/);
    const day = due!.replaceAll("-", "");
    const event = ics.split("BEGIN:VEVENT").find((part) => new RegExp(`DTSTART[^:\\r\\n]*:${day}\\b`).test(part));
    expect(event, `an event on ${due}`).toBeTruthy();
    expect(event).toContain(title);
    await expect(page.getByRole("dialog", { name: "Add your dates to your calendar" })).toBeVisible();
  } finally {
    // as the other tests expect it: the recorded reading of the bank's letter, and no such letter
    writeFileSync(FAKE_CLAUDE_SCENARIO, scenario);
    for (const added of (await apiGet<Letter[]>(page, "/api/documents")).filter((d) => d.filename === letter.filename)) {
      await apiSend(page, "DELETE", `/api/documents/${added.id}?purge=true`);
    }
  }
});

test("a letter deleted for good is gone", async ({ page }) => {
  const letter = await readLetter(page);
  await open(page, `/documents/${letter.id}`);
  await page.getByRole("main").getByRole("button", { name: /^Delete$/ }).click();
  const confirm = page.getByRole("dialog", { name: "Delete this letter?" });
  await expect(confirm.getByText("This also removes")).toBeVisible();
  await confirm.getByRole("button", { name: "Delete letter" }).click();

  await page.waitForURL(/\/inbox$/);
  await expect(page.getByText("Letter deleted").first()).toBeVisible();
  expect((await apiGet<Letter[]>(page, "/api/documents")).map((d) => d.filename)).not.toContain(FILE);
  for (const path of [`/api/documents/${letter.id}`, `/api/documents/${letter.id}/file`, `/api/documents/${letter.id}/thumbnail.jpg`]) {
    expect((await page.request.get(path, READ)).status(), path).toBe(404);
  }
});

interface StoredLetter extends Letter {
  mime: string;
  source: string;
  status: string;
}

test("an e-mail saved from Outlook comes in as an e-mail with its bill", async ({ page }) => {
  await open(page, "/inbox", "Inbox");
  await page.locator("input[type=file][multiple]").first().setInputFiles(OUTLOOK_FILE);
  const dialog = page.getByRole("dialog", { name: "Add this letter?" });
  // the file's row says what it is: an e-mail, like a saved .eml
  const files = dialog.getByRole("list", { name: "Files to add" });
  await expect(files).toContainText("outlook-bill.msg");
  await expect(files).toContainText("E\u2011mail");
  await dialog.getByRole("switch", { name: /Keep private/ }).click();
  await dialog.getByRole("button", { name: "Store privately" }).click();
  await expect(dialog).toBeHidden();

  let mail: StoredLetter | undefined;
  let bill: StoredLetter | undefined;
  await expect
    .poll(
      async () => {
        const docs = await apiGet<StoredLetter[]>(page, "/api/documents");
        mail = docs.find((d) => d.filename === "outlook-bill.eml");
        bill = mail && docs.find((d) => d.source === `email:${mail!.id}`);
        return [mail?.mime, bill?.filename, bill?.mime];
      },
      { message: "the e-mail and its bill are in Ordnung", timeout: 30_000 },
    )
    .toEqual(["message/rfc822", "Stromrechnung_2026-09.pdf", "application/pdf"]);
  expect([mail!.status, bill!.status]).not.toContain("failed");
  await expect(page.getByText(/This PDF could not be opened/)).toHaveCount(0);

  // the e-mail's page lists the bill it brought
  await open(page, `/documents/${mail!.id}`);
  await expect(page.getByRole("main").getByText("Stromrechnung_2026-09.pdf").first()).toBeVisible();

  for (const doc of [bill!, mail!]) {
    const res = await page.request.delete(`/api/documents/${doc.id}?purge=true`, { headers: { "X-Ordnung-Client": "web" } });
    expect(res.ok(), `DELETE /api/documents/${doc.id} → ${res.status()}`).toBe(true);
  }
});
