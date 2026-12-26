/**
 * Shared steps for the e2e suite: talking to the demo API with the page's session, finding demo letters
 * by their sample's file name and demo contracts by their category, the New-mail tray, waiting for a page to
 * settle, the raw-enum guard, the axe scan, light and dark on one page load, the real app put back as the specs
 * share it, a made-up letter dated from today for the real app's fake Claude, and a phone's browser for the real
 * app's phone access.
 */
import { readFileSync } from "node:fs";
import AxeBuilder from "@axe-core/playwright";
import { test as base, devices, expect, request, type Browser, type BrowserContext, type BrowserContextOptions, type Locator, type Page, type TestInfo } from "@playwright/test";
import type { Contract, ContractCategory, Household } from "@/api/types";
import { assertNoRawEnums } from "@/lib/copy";
import { PHONE_BASE_URL, REAL_BASE_URL, REAL_STORAGE_STATE } from "./env";

/** `test` that also fails when the app throws an uncaught error in the browser. */
export const test = base.extend<{ pageErrors: void }>({
  pageErrors: [
    async ({ page }, use) => {
      const errors: string[] = [];
      page.on("pageerror", (err) => errors.push(err.stack ?? err.message));
      await use();
      expect(errors, "uncaught errors in the page").toEqual([]);
    },
    { auto: true },
  ],
});
export { expect };

// ------------------------------------------------------------------------------------------------
// API (same cookie as the page; non-GET requests need the app's CSRF header)
// ------------------------------------------------------------------------------------------------

const CLIENT = { "X-Ordnung-Client": "web" };

/**
 * A read retries a connection the server dropped as it was sent: uvicorn closes a keep-alive connection
 * after 5 s without a request, and Playwright's request context reuses it with no idle limit of its own,
 * so a read sent just under 5 s after the last one can end in "socket hang up" (ECONNRESET, the only error
 * `maxRetries` retries). Changes are never retried: one that reached the server must not run twice.
 */
export const READ = { maxRetries: 2 } as const;

const pad = (n: number) => String(n).padStart(2, "0");
const isoDay = (d: Date) => `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`;
const germanDay = (d: Date) => `${pad(d.getDate())}.${pad(d.getMonth() + 1)}.${d.getFullYear()}`;
const daysFrom = (d: Date, n: number) => new Date(d.getFullYear(), d.getMonth(), d.getDate() + n);

/**
 * A made-up letter of `e2e/fixtures/` and the reading the real app's fake Claude gives for it, its dates filled in
 * from today: {{LETTER}}/{{LETTER_DE}} two days ago, {{DUE}}/{{DUE_DE}} a weekday about two weeks ahead. A fixed
 * date would age: one more than two weeks before the day its letter comes in is history, kept off Today and the
 * calendar file.
 */
export function datedLetter<T>(path: string): T {
  const today = new Date();
  let due = daysFrom(today, 14);
  while (due.getDay() === 0 || due.getDay() === 6) due = daysFrom(due, 1);
  const letter = daysFrom(today, -2);
  const values: Record<string, string> = { LETTER: isoDay(letter), LETTER_DE: germanDay(letter), DUE: isoDay(due), DUE_DE: germanDay(due) };
  return JSON.parse(readFileSync(path, "utf8").replace(/\{\{(\w+)\}\}/g, (all: string, key: string) => values[key] ?? all)) as T;
}

export async function apiGet<T>(page: Page, path: string): Promise<T> {
  const res = await page.request.get(path, READ);
  expect(res.ok(), `GET ${path} → ${res.status()}`).toBe(true);
  return (await res.json()) as T;
}

export async function apiPatch<T>(page: Page, path: string, data: unknown): Promise<T> {
  const res = await page.request.patch(path, { data, headers: CLIENT });
  expect(res.ok(), `PATCH ${path} → ${res.status()}`).toBe(true);
  return (await res.json()) as T;
}

/** A change (`POST`, `PUT`, `DELETE`…) with the page's session; the answer's JSON (`null` for 204). */
export async function apiSend<T>(page: Page, method: "POST" | "PUT" | "PATCH" | "DELETE", path: string, data?: unknown): Promise<T> {
  const res = await page.request.fetch(path, { method, data, headers: CLIENT });
  expect(res.ok(), `${method} ${path} → ${res.status()} ${res.ok() ? "" : await res.text()}`).toBe(true);
  return (res.status() === 204 ? null : await res.json()) as T;
}

export interface TourState {
  active: boolean;
  step: number;
  completed: boolean;
}

/** Put the demo tour at a step (0-based), or hide it (`null`), before the page loads it. */
export function setTour(page: Page, step: number | null): Promise<TourState> {
  return apiPatch<TourState>(page, "/api/demo/tour", step === null ? { active: false, completed: true } : { active: true, step, completed: false });
}

// ------------------------------------------------------------------------------------------------
// Demo letters: found by their sample's file name, never by the title the model wrote
// ------------------------------------------------------------------------------------------------

/** A letter as `GET /api/documents` lists it. */
export interface Letter {
  id: string;
  filename: string;
  title: string | null;
}

/** A to-do of a letter, as `GET /api/documents/{id}` lists it. */
export interface LetterItem {
  id: string;
  kind: string;
  title: string;
  status: string;
  due_date: string | null;
}

/**
 * The demo letter read from the sample `file` ("08_rechnung_techmarkt.pdf"). A sample's file name never
 * changes; its title is the model's and changes with every re-recording of the demo, so a test finds its
 * letter by the file and reads the title from the API when it needs it (the database is prebuilt: ids may
 * change too).
 */
export async function letter(page: Page, file: string): Promise<Letter> {
  const docs = await apiGet<Letter[]>(page, "/api/documents");
  const doc = docs.find((d) => d.filename === file);
  expect(doc, `no demo letter from the sample ${file} (the Inbox has ${docs.map((d) => d.filename).join(", ")})`).toBeTruthy();
  return doc!;
}

/** Id of the demo letter read from the sample `file` ({@link letter}). */
export async function letterId(page: Page, file: string): Promise<string> {
  return (await letter(page, file)).id;
}

/** A letter's title and to-dos, from its own page's API (`id`: {@link letterId}, or a New-mail letter's {@link openMail}). */
export async function letterDetail(page: Page, id: string): Promise<{ title: string; items: LetterItem[] }> {
  const { document, items } = await apiGet<{ document: Letter; items: LetterItem[] }>(page, `/api/documents/${id}`);
  expect(document.title, `the letter ${document.filename} has a title`).toBeTruthy();
  return { title: document.title!, items };
}

/** The one to-do of `kind` on the letter `id` (fails naming the letter's to-dos when there is none). */
export async function letterItem(page: Page, id: string, kind: string): Promise<LetterItem> {
  const { title, items } = await letterDetail(page, id);
  const found = items.filter((i) => i.kind === kind);
  expect(found.length, `one ${kind} to-do on “${title}” (it has ${items.map((i) => `${i.kind} “${i.title}”`).join(", ") || "none"})`).toBe(1);
  return found[0]!;
}

// ------------------------------------------------------------------------------------------------
// Demo contracts: found by what they are, never by the name the model gave them
// ------------------------------------------------------------------------------------------------

/**
 * The one demo contract of `category` ("mobile", "insurance"…), as `GET /api/contracts` lists it. A contract's
 * name is the model's and changes with a re-recording ("Stromliefervertrag" became "MusterStrom Flex" with
 * prompt 11), so a test finds its contract by what it is and builds the text it expects from `name`
 * ({@link shownAs}). Fails, naming the demo's contracts, unless exactly one contract is of that category —
 * never another contract in its place.
 */
export async function contractOf(page: Page, category: ContractCategory): Promise<Contract> {
  const all = await apiGet<Contract[]>(page, "/api/contracts");
  const found = all.filter((c) => c.category === category);
  expect(found.map((c) => c.name), `one ${category} contract in the demo (it has ${all.map((c) => `${c.category} “${c.name}”`).join(", ")})`).toHaveLength(1);
  return found[0]!;
}

const escapeRegExp = (s: string) => s.replace(/[.*+?^${}()|[\]\\/]/g, "\\$&");

/**
 * `text` (a title from the API) as the app shows it, as a pattern: on screen amounts, dates and references
 * are glued with no-break spaces and hyphens, and long German words carry soft hyphens (display only), so
 * the page's text isn't the API's character for character. `whole`: the text and nothing else.
 */
export function shownAs(text: string, { whole = false }: { whole?: boolean } = {}): RegExp {
  const body = [...text.trim()]
    .map((ch) => (/\s/.test(ch) ? "[\\s\\u00a0\\u202f]+" : ch === "-" ? "[-\\u2011]" : escapeRegExp(ch)))
    .join("\\u00ad?");
  return new RegExp(whole ? `^${body}$` : body);
}

// ------------------------------------------------------------------------------------------------
// Pages
// ------------------------------------------------------------------------------------------------

/**
 * Wait until no (finite) animation is running for a few frames. With reduced motion the app still
 * fades content in (opacity only), and a theme switch moves every colour for 150 ms; a scan in the middle
 * would measure washed-out text.
 *
 * The calm frames are counted by this call alone, from its first frame on, and only in frames. A change just
 * made (`page.emulateMedia`, a click) shows within the next two frames: the app hears of a new colour scheme
 * there and sets its `dark` class, and the transitions start in that frame's style update. A count kept from an
 * earlier call, or a check made before that frame, finds the page still and returns while the colours are still
 * old, and the scan then runs mid-transition (a 4.4:1 button label in dark mode, now and then).
 *
 * settle() cannot see a change that starts later, such as one waiting for a server answer or a timer: wait for
 * its result first, as the specs do with toHaveClass or toBeVisible. Call it on a loaded page: a navigation
 * during the call ends it with an error (wait for the load first).
 */
export async function settle(page: Page): Promise<void> {
  await page.evaluate(
    () =>
      new Promise<void>((resolve) => {
        let calm = 0;
        const frame = () => {
          // getAnimations() brings styles up to date first, so a transition due to start is already in the list
          const busy = document.getAnimations().some((a) => a.playState === "running" && a.effect?.getTiming().iterations !== Infinity);
          calm = busy ? 0 : calm + 1;
          if (calm >= 3) resolve();
          else requestAnimationFrame(frame);
        };
        requestAnimationFrame(frame);
      }),
  );
}

/**
 * Navigate and wait until the page has its data and is still: network idle, its `<h1>` visible
 * (`heading`, when given), no fades — and not the app's "Something went wrong" screen.
 */
export async function open(page: Page, path: string, heading?: string | RegExp): Promise<void> {
  await page.goto(path);
  await page.waitForLoadState("networkidle");
  const h1 = page.getByRole("main").getByRole("heading", { level: 1 }).first();
  await expect(h1).toBeVisible();
  await expect(h1, `${path} crashed`).not.toHaveText("Something went wrong on this page");
  if (heading) await expect(h1).toHaveText(heading);
  await settle(page);
}

interface MailTrayItem {
  id: string;
  sender: string;
  opened: boolean;
  doc_id: string | null;
}

/** The New-mail envelope of a sender on the Inbox. */
export function envelope(page: Page, sender: string): Locator {
  return page
    .getByRole("region", { name: /^New mail/ })
    .getByRole("listitem")
    .filter({ hasText: sender })
    .first();
}

/**
 * The letter a New-mail letter became once it was opened (a tray letter is no letter until then): found by
 * its tray sender, as the tray names it — never by the title the model gave it.
 */
export async function mailLetterId(page: Page, sender: string): Promise<string> {
  const tray = await apiGet<MailTrayItem[]>(page, "/api/demo/mail");
  const item = tray.find((t) => t.sender.startsWith(sender));
  expect(item, `a New-mail letter from ${sender}`).toBeTruthy();
  expect(item!.doc_id, `the New-mail letter from ${sender} was opened`).toBeTruthy();
  return item!.doc_id!;
}

/**
 * Open a New-mail letter and wait for the viewer: `id` is the letter it became. The demo tray is shared by
 * all tests of a run: when the letter was already opened (a retry), go straight to its document.
 */
export async function openMail(page: Page, sender: string): Promise<{ fresh: boolean; id: string }> {
  const tray = await apiGet<MailTrayItem[]>(page, "/api/demo/mail");
  const item = tray.find((t) => t.sender.startsWith(sender));
  expect(item, `a New-mail letter from ${sender}`).toBeTruthy();
  if (item!.opened && item!.doc_id) {
    await open(page, `/documents/${item!.doc_id}`);
    return { fresh: false, id: item!.doc_id };
  }
  await open(page, "/inbox");
  await envelope(page, sender).getByRole("button", { name: "Let Ordnung read it" }).click();
  // one letter read from the tray → the Inbox opens it once the stepper is done
  await page.waitForURL(/\/documents\/doc_/, { timeout: 30_000 });
  await page.waitForLoadState("networkidle");
  return { fresh: true, id: await mailLetterId(page, sender) };
}

// ------------------------------------------------------------------------------------------------
// Raw enum values (SPEC §14 copy table) — reuses the app's own guard from `src/lib/copy.ts`
// ------------------------------------------------------------------------------------------------

/** Fail when the visible text of the page shows a raw enum value ("needs_review", a bare "deadline" badge…). */
export async function expectNoRawEnums(page: Page, where: string): Promise<void> {
  const { text, leaves } = await page.evaluate(() => {
    const visible = (el: Element) => (el as HTMLElement).checkVisibility?.({ checkOpacity: true, checkVisibilityCSS: true }) ?? true;
    const leaves: string[] = [];
    for (const el of Array.from(document.body.querySelectorAll("*"))) {
      if (el.children.length || el.closest("script,style,noscript,textarea,[contenteditable]")) continue;
      const t = (el.textContent ?? "").trim();
      if (t && visible(el)) leaves.push(t);
    }
    return { text: document.body.innerText, leaves };
  });
  expect(() => assertNoRawEnums(text), `${where}: page text`).not.toThrow();
  for (const leaf of leaves) expect(() => assertNoRawEnums(leaf, { exactWord: true }), `${where}: "${leaf}"`).not.toThrow();
}

// ------------------------------------------------------------------------------------------------
// Accessibility
// ------------------------------------------------------------------------------------------------

const AXE_TAGS = ["wcag2a", "wcag2aa", "wcag21a", "wcag21aa", "wcag22aa", "best-practice"];

/**
 * The evidence highlights drawn over a letter's page image are as tall as the printed line they
 * mark, so they can't be 24 px apart. WCAG 2.5.8's "equivalent" exception applies: every highlight
 * has a full-size "show … on the page" button next to its fact. Only this rule and these targets.
 */
function isExempt(ruleId: string, target: string): boolean {
  return ruleId === "target-size" && target.startsWith("button[data-highlight=");
}

/**
 * axe-core scan of the whole page (WCAG 2.2 A/AA + best practices): no serious or critical
 * violations. Minor/moderate findings are attached to the report (not failures).
 */
export async function expectAccessible(page: Page, testInfo: TestInfo, name: string): Promise<void> {
  await settle(page);
  const results = await new AxeBuilder({ page }).withTags(AXE_TAGS).analyze();
  const violations = results.violations
    .map((v) => ({ ...v, nodes: v.nodes.filter((n) => !isExempt(v.id, n.target.join(" "))) }))
    .filter((v) => v.nodes.length);
  const blocking = violations.filter((v) => v.impact === "serious" || v.impact === "critical");
  const minor = violations.filter((v) => !blocking.includes(v));
  if (minor.length) {
    await testInfo.attach(`axe-minor-${name}.json`, {
      body: JSON.stringify(minor.map((v) => ({ id: v.id, impact: v.impact, help: v.help, targets: v.nodes.map((n) => n.target.join(" ")) })), null, 2),
      contentType: "application/json",
    });
  }
  const summary = blocking.map(
    (v) => `${v.id} (${v.impact}): ${v.help}\n${v.nodes.map((n) => `    ${n.target.join(" ")} — ${n.failureSummary?.split("\n").slice(1).join(" ").trim()}`).join("\n")}`,
  );
  expect(summary, `${name}: serious/critical axe violations`).toEqual([]);
}

// ------------------------------------------------------------------------------------------------
// Light and dark on one page load
// ------------------------------------------------------------------------------------------------

export type Theme = "light" | "dark";

/**
 * Switch the theme the way the app follows the system's (no theme chosen in Settings). Colour transitions
 * are switched off for the moment of the switch, so the probes don't measure colours half-way.
 */
export async function setTheme(page: Page, theme: Theme): Promise<void> {
  await page.evaluate(() => {
    const style = document.createElement("style");
    style.id = "__sweep_theme";
    style.textContent = "*,*::before,*::after{transition:none!important}";
    document.head.appendChild(style);
  });
  await page.emulateMedia({ colorScheme: theme });
  const followed = theme === "dark" ? /\bdark\b/ : /^(?![\s\S]*\bdark\b)/;
  try {
    await expect(page.locator("html")).toHaveClass(followed, { timeout: 5_000 });
  } catch {
    // a busy machine can lose the change of the system's scheme: once more, from the other one
    await page.emulateMedia({ colorScheme: theme === "dark" ? "light" : "dark" });
    await page.emulateMedia({ colorScheme: theme });
    await expect(page.locator("html")).toHaveClass(followed);
  }
  await page.evaluate(() => {
    // a style read makes the new colours final before transitions come back
    void getComputedStyle(document.body).color;
    document.getElementById("__sweep_theme")?.remove();
  });
  await settle(page);
}

/** {@link expectAccessible} in light, then in dark, on the page as it is (no reload); ends in light. */
export async function expectAccessibleInBothThemes(page: Page, testInfo: TestInfo, name: string): Promise<void> {
  for (const theme of ["light", "dark"] as const) {
    await setTheme(page, theme);
    await expectAccessible(page, testInfo, `${name}-${theme}`);
  }
  await setTheme(page, "light");
}

// ------------------------------------------------------------------------------------------------
// The real app as the specs share it (project "real-app")
// ------------------------------------------------------------------------------------------------

/** The real app's person: the demo persona, as the global setup sets it up (e2e/global-setup.ts). */
const REAL_PERSON = "Sam Rivera";
/** The name of the file the real-app specs upload (`REAL_LETTER` in e2e/env.ts: the bank's letter, addressed to {@link REAL_PERSON}). */
const REAL_LETTER_FILE = "19_bank_preisaenderung.pdf";

/**
 * Put the real app back as its specs share it: the person named {@link REAL_PERSON}, no one in the household, and
 * no letter from {@link REAL_LETTER_FILE} (each deleted for good once its reading is over, so none is cut off). A
 * spec that renames the person or adds that letter puts things back itself, but a test that times out never gets
 * there: Playwright closes its page, and the next spec found "Alex Rivera", or the letter already in. So every
 * real-app spec that uses the persona or that file calls this first, and one failure stays one failure. It uses a
 * request context of its own (the real app's address and session), so it works in any hook, after a timeout too.
 */
export async function resetRealApp(): Promise<void> {
  const api = await request.newContext({ baseURL: REAL_BASE_URL, storageState: REAL_STORAGE_STATE, extraHTTPHeaders: CLIENT });
  const read = async <T>(path: string): Promise<T> => {
    const res = await api.get(path, READ);
    expect(res.ok(), `GET ${path} → ${res.status()}`).toBe(true);
    return (await res.json()) as T;
  };
  const send = async (method: "PUT" | "PATCH" | "DELETE", path: string, data?: unknown): Promise<void> => {
    const res = await api.fetch(path, { method, data });
    expect(res.ok(), `${method} ${path} → ${res.status()} ${res.ok() ? "" : await res.text()}`).toBe(true);
  };
  const letters = async () => (await read<(Letter & { status: string })[]>("/api/documents")).filter((d) => d.filename === REAL_LETTER_FILE);
  try {
    if ((await read<{ name: string }>("/api/profile")).name !== REAL_PERSON) await send("PUT", "/api/profile", { name: REAL_PERSON });
    const household = await read<Household>("/api/household");
    const answered = [...Object.keys(household.filed), ...household.mine];
    if (answered.length) await send("PATCH", "/api/household", { letters: Object.fromEntries(answered.map((id) => [id, null])) });
    if (household.members.length) {
      // twice: the people removed by the first change keep their letters' links one change longer (for Undo)
      for (let n = 0; n < 2; n++) await send("PUT", "/api/household", { base: (await read<Household>("/api/household")).version, members: [] });
    }
    await expect
      .poll(async () => (await letters()).map((d) => d.status).filter((s) => s === "queued" || s === "processing"), {
        message: `every ${REAL_LETTER_FILE} is read before it goes`,
        timeout: 30_000,
      })
      .toEqual([]);
    for (const letter of await letters()) await send("DELETE", `/api/documents/${letter.id}?purge=true`);
    expect((await read<{ name: string }>("/api/profile")).name, "the real app's person").toBe(REAL_PERSON);
    expect((await read<Household>("/api/household")).members, "the real app's household").toEqual([]);
    expect(await letters(), `letters from ${REAL_LETTER_FILE}`).toEqual([]);
  } finally {
    await api.dispose();
  }
}

// ------------------------------------------------------------------------------------------------
// A phone (the real app's phone access, e2e/real-app-phone.spec.ts)
// ------------------------------------------------------------------------------------------------

/**
 * A phone's browser on the home network: a Pixel 7 (412 px wide, touch, Chrome on Android) that opens the real
 * app's phone listener ({@link PHONE_BASE_URL}). It starts with no cookies at all — not the computer's session
 * the project's tests start from (a context made in a test inherits the project's `storageState` unless told
 * otherwise, and cookies ignore ports) — and clicks through the certificate warning, as a phone does once:
 * Ordnung made the certificate itself. `options` add to (or replace) these.
 */
export function phoneContext(browser: Browser, options: BrowserContextOptions = {}): Promise<BrowserContext> {
  return browser.newContext({
    ...devices["Pixel 7"],
    ignoreHTTPSErrors: true,
    locale: "en-GB",
    baseURL: PHONE_BASE_URL,
    storageState: { cookies: [], origins: [] },
    ...options,
  });
}

// ------------------------------------------------------------------------------------------------
// Where keyboard focus is, frame by frame (it must never fall to the page: a screen reader then says nothing and
// Tab starts again at the top)
// ------------------------------------------------------------------------------------------------

/** A place focus stopped at: ms since {@link watchFocus}, and what had it (`BODY` or `nothing`: the page). */
export type FocusStop = [ms: number, what: string];

interface FocusWatch {
  since: number;
  stops: FocusStop[];
  /** When focus last left for nothing (a focusout with no new place), to date a drop from then. */
  leftAt: number | null;
  /** Focus seen on the page by the last look, and since when: a drop once the next look still finds it there. */
  onPageSince: number | null;
  /** Focus moved (focusin or focusout) since the last look. */
  moved: boolean;
}

/**
 * From now on, note where focus is after every frame is drawn, and each time that changes. Read the notes with
 * {@link focusStops} and {@link pageDrops}; a page load ends the watch.
 *
 * A look runs right after each frame is drawn, but other tasks can run between the drawing and the look. So focus
 * found on the page by one look counts as a drop only when the next look finds it still there and focus did not move
 * in between: a frame was then drawn with it. Focus that is on the page only between two frames (the button pressed
 * is removed, and the next frame's own work moves focus on before it is drawn) is never shown or told to anyone, and
 * is not counted. A drop is dated from the focusout that left focus to nothing, when there was one.
 */
export async function watchFocus(page: Page): Promise<void> {
  await page.evaluate(() => {
    const describe = (el: Element | null): string => {
      if (!el) return "nothing";
      if (el === document.body) return "BODY";
      const name = (el.getAttribute("aria-label") ?? el.textContent ?? "").replace(/\s+/g, " ").trim().slice(0, 40);
      return `${el.tagName}${el.id ? `#${el.id}` : ""}${name ? ` "${name}"` : ""}`;
    };
    const watch: FocusWatch = { since: performance.now(), stops: [], leftAt: null, onPageSince: null, moved: false };
    (window as unknown as { __focusWatch: FocusWatch }).__focusWatch = watch;
    const ms = (t: number) => Math.round(t - watch.since);
    document.addEventListener("focusin", () => (watch.moved = true));
    document.addEventListener("focusout", (e) => {
      watch.moved = true;
      if (!e.relatedTarget) watch.leftAt = performance.now();
    });
    const look = () => {
      const what = describe(document.activeElement);
      const last = watch.stops[watch.stops.length - 1];
      if (what === "BODY" || what === "nothing") {
        if (watch.onPageSince !== null && !watch.moved) {
          if (last?.[1] !== what) watch.stops.push([ms(watch.onPageSince), what]);
        } else watch.onPageSince = watch.leftAt ?? performance.now();
      } else {
        watch.onPageSince = null;
        if (last?.[1] !== what) watch.stops.push([ms(performance.now()), what]);
      }
      watch.leftAt = null;
      watch.moved = false;
      // a timer set in a frame's callback runs once that frame is drawn
      requestAnimationFrame(() => setTimeout(look, 0));
    };
    look();
  });
}

/** Every place focus stopped at since {@link watchFocus}, in order (the first is where it was when the watch began). */
export async function focusStops(page: Page): Promise<FocusStop[]> {
  return page.evaluate(() => (window as unknown as { __focusWatch?: FocusWatch }).__focusWatch?.stops ?? []);
}

/** The stops since {@link watchFocus} where focus was on the page (`BODY`) or nowhere: none is the goal. */
export async function pageDrops(page: Page): Promise<FocusStop[]> {
  return (await focusStops(page)).filter(([, what]) => what === "BODY" || what === "nothing");
}

/**
 * With forced colours on (Windows high contrast; emulate them first), `off`, a button that is off but keeps focus
 * (aria-disabled, not disabled), is painted as a natively disabled button is, and not as `on`, an enabled control
 * beside it. Forced colours replace author colours, so the dimming that marks `off` elsewhere is gone there: on main
 * an aria-disabled Next looked exactly like the enabled Previous. The disabled button compared with is a copy of
 * `off` (same classes, so the same border), natively disabled, put beside it for the measurement (new, it has no
 * fade under way).
 */
export async function expectPaintedOff(off: Locator, on: Locator): Promise<void> {
  const paint = (el: Element) => {
    const style = getComputedStyle(el);
    return { color: style.color, border: style.borderTopColor };
  };
  // the buttons fade between colours (150 ms): measured once the change to forced colours has faded in
  const faded = (el: Element) => Promise.all(el.getAnimations().map((a) => a.finished.catch(() => undefined))).then(() => undefined);
  await off.evaluate(faded);
  await on.evaluate(faded);
  const offPaint = await off.evaluate(paint);
  const disabledPaint = await off.evaluate((el) => {
    const twin = el.cloneNode(false) as HTMLButtonElement;
    twin.removeAttribute("id");
    twin.removeAttribute("aria-disabled");
    twin.disabled = true;
    twin.textContent = "Off";
    el.after(twin);
    const style = getComputedStyle(twin);
    const measured = { color: style.color, border: style.borderTopColor };
    twin.remove();
    return measured;
  });
  expect(offPaint, "painted as a disabled button is").toEqual(disabledPaint);
  expect(offPaint.color, "painted unlike the enabled control beside it").not.toBe((await on.evaluate(paint)).color);
}
