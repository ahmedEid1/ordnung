/**
 * Claude worked a to-do's date out on its own and got another one than Ordnung (ADR 0026): its "Please check" card
 * names both dates and Claude's reason, and has one button for each.
 */
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { fireEvent, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { qk } from "@/api/hooks";
import type { Item } from "@/api/types";
import { makeTestQueryClient, renderWithProviders } from "@/test/render";
import { Toaster } from "@/components/ui/Toast";
import { ItemsList } from "./ItemsList";
import { VerdictCard } from "./VerdictCard";
import { DocumentWarnings } from "./Warnings";
import { makeDetail, makeDoc, makeItem, makeReceipt } from "./fixtures";
import { needsArrivalDate, secondOpinion } from "./verdict";
import { spanCopy, spanDetails } from "./trace/copy";
import type { TraceSpan } from "@/api/types";

const OURS = "2026-10-21";
const THEIRS = "2026-10-14";

function doubted(over: Partial<Item> = {}, second: Partial<NonNullable<Item["evidence"][number]["second"]>> = {}): Item {
  return makeItem({
    id: "itm_objection",
    title: "File an objection",
    due_date: THEIRS,
    evidence: [
      {
        doc_id: "doc_1",
        page: 1,
        quote: "innerhalb eines Monats nach Bekanntgabe",
        grounding: "verified",
        value_consistent: false,
        score: 100,
        boxes: [],
        second: { date: THEIRS, why: "The envelope shows it was served on 14 September.", ours: OURS, ...second },
      },
    ],
    ...over,
  });
}

let saved: { call: string; body: unknown }[] = [];
let source: Item["due_date_source"]; // of the date as the server saved it
beforeEach(() => {
  saved = [];
  source = "computed";
  vi.stubGlobal("fetch", async (input: RequestInfo | URL, init?: RequestInit) => {
    if (init?.method && init.method !== "GET")
      saved.push({ call: `${init.method} ${new URL(String(input), "http://localhost").pathname}`, body: init.body ? JSON.parse(String(init.body)) : null });
    return new Response(JSON.stringify({ due_date_source: source }), { status: 200, headers: { "Content-Type": "application/json" } });
  });
});
afterEach(() => vi.unstubAllGlobals());

function render(item: Item) {
  const client = makeTestQueryClient();
  client.setQueryData(qk.rules, []);
  renderWithProviders(<DocumentWarnings detail={makeDetail({ document: makeDoc({ status: "needs_review" }), items: [item] })} />, { client });
}

describe("a to-do with two dates", () => {
  it("names both dates, Claude's reason and which one counts meanwhile", () => {
    render(doubted());
    expect(
      screen.getByText(
        "Ordnung counted Wed 21 Oct 2026. Claude worked it out on its own and got Wed 14 Oct 2026. Claude's reason: “The envelope shows it was served on 14 September.” Until you say which is right, the earlier one counts.",
      ),
    ).toBeInTheDocument();
    expect(screen.getAllByRole("button").map((b) => b.textContent)).toEqual([
      "“innerhalb eines Monats nach Bekanntgabe”",
      "Wed 14 Oct 2026 is right",
      "Wed 21 Oct 2026 is right",
      "Another date",
      "Not a real to-do",
    ]);
  });

  it("confirms the date it stands at", async () => {
    render(doubted());
    await userEvent.setup().click(screen.getByRole("button", { name: "Wed 14 Oct 2026 is right" }));
    await waitFor(() => expect(saved).toEqual([{ call: "POST /api/items/itm_objection/confirm", body: null }]));
  });

  it("takes the other one", async () => {
    render(doubted());
    await userEvent.setup().click(screen.getByRole("button", { name: "Wed 21 Oct 2026 is right" }));
    await waitFor(() => expect(saved).toEqual([{ call: "PATCH /api/items/itm_objection", body: { due_date: OURS } }]));
  });

  it.each(["computed", "manual"] as const)("says whether the date taken stays Ordnung's (%s)", async (as) => {
    source = as;
    renderWithProviders(
      <>
        <DocumentWarnings detail={makeDetail({ document: makeDoc({ status: "needs_review" }), items: [doubted()] })} />
        <Toaster />
      </>,
    );
    await userEvent.setup().click(screen.getByRole("button", { name: "Wed 21 Oct 2026 is right" }));
    expect(await screen.findByText(as === "manual" ? /^You set this date yourself/ : /^It stays Ordnung's date/)).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Undo" })).toBeNull(); // the question wouldn't come back
  });

  it("can undo a later change of a date the person had settled", async () => {
    source = "manual";
    renderWithProviders(
      <>
        <ItemsList items={[doubted({ grounding: "user", due_date_source: "manual" })]} docId="doc_1" />
        <Toaster />
      </>,
    );
    const user = userEvent.setup();
    await user.click(screen.getByRole("button", { name: /More actions for/ }));
    await user.click(await screen.findByRole("menuitem", { name: "Change date" }));
    fireEvent.change(screen.getByLabelText(/New date for/), { target: { value: OURS } });
    await user.click(screen.getByRole("button", { name: "Save date" }));
    expect(await screen.findByText(/^You set this date yourself/)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Undo" })).toBeInTheDocument();
  });

  it("offers no two dates once a new fact gave it a third", () => {
    render(doubted({ due_date: "2026-10-23" }));
    expect(screen.getByText(/^When this letter was read, Ordnung counted Wed 21 Oct 2026 and Claude got Wed 14 Oct 2026\..*The date has changed since, so check it against the letter\.$/)).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /is right/ })).toBeNull();
    expect(screen.getByRole("button", { name: "Correct" })).toBeInTheDocument();
  });

  it("says that Ordnung's counts when Claude's earlier one can't be right", () => {
    render(doubted({ due_date: OURS }, { date: "2025-10-14", why: "" }));
    expect(screen.getByText(/got Tue 14 Oct 2025\. Until you say which is right, Ordnung's date counts\.$/)).toBeInTheDocument();
  });

  it("says too that the amount isn't the sentence's", () => {
    const note = "The amount doesn't appear in the sentence it was taken from — please check it.";
    render(doubted({ computation: makeReceipt({ warnings: [note] }) }));
    expect(screen.getByText(/^The amount doesn't appear in the sentence it was taken from — please check it\. Ordnung counted Wed 21 Oct 2026\./)).toBeInTheDocument();
  });

  it("names both for a deadline Ordnung added itself", () => {
    render(doubted({ slot_key: "check:reading", kind: "deadline" }));
    expect(screen.getByText(/^Ordnung worked this date out from the letter's own instructions.*Ordnung counted Wed 21 Oct 2026\. Claude worked it out on its own and got Wed 14 Oct 2026\./)).toBeInTheDocument();
  });

  it("isn't called a date missing from the letter in the card above", () => {
    const item = doubted();
    const client = makeTestQueryClient();
    client.setQueryData(qk.rules, []);
    renderWithProviders(<VerdictCard detail={makeDetail({ document: makeDoc({ status: "needs_review" }), items: [item] })} primary={item} onAskArrival={() => {}} />, { client });
    expect(screen.getByText("Ordnung and Claude got different dates — please say below which is right.")).toBeInTheDocument();
    expect(screen.queryByText(/couldn't find this date/)).toBeNull();
  });
});

it("is nothing to ask about when the two agree, or when there was no second date", () => {
  expect(secondOpinion(doubted({ due_date: OURS }, { date: OURS }))).toBeNull();
  expect(secondOpinion(makeItem({}))).toBeNull();
});

it("doesn't ask when the letter arrived for a date the person set", () => {
  const court = makeItem({ kind: "deadline", due_date: THEIRS, date_spec: { type: "relative", anchor: "receipt", nature: "objection" } as Item["date_spec"], computation: makeReceipt({}) });
  expect(needsArrivalDate(court, { received_date: null })).toBe(true);
  expect(needsArrivalDate({ ...court, due_date_source: "manual" }, { received_date: null })).toBe(false);
});

describe("How it was read", () => {
  const span = (attributes: Record<string, unknown>) => ({ kind: "model", key: "run/model:second_check", name: "Second check", status: "ok", attributes }) as unknown as TraceSpan;
  it("names the step and how many dates it worked out", () => {
    const step = span({ dates_asked: 3, dates_answered: 2 });
    expect(spanCopy(step).title).toBe("Claude works out the dates again, on its own");
    expect(spanDetails(step)).toContainEqual(expect.objectContaining({ value: "2 of 3 worked out again" }));
  });
  it("says so when no answer could be used", () => {
    const step = span({ dates_asked: 3, dates_answered: null, outcome: "invalid" });
    expect(spanCopy(step).flag).toEqual({ text: "Answer didn't fit — left out", tone: "warn" });
    expect(spanDetails(step)).toContainEqual(expect.objectContaining({ value: "No usable answer — the dates stay as Ordnung worked them out" }));
  });
});
