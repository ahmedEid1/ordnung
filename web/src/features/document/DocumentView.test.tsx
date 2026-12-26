import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { renderWithProviders, makeTestQueryClient } from "@/test/render";
import { qk } from "@/api/hooks";
import type { DocumentDetail } from "@/api/types";
import { assertNoRawEnumsInElement } from "@/lib/copy";
import { createMockServer } from "@/mocks/server";
import { toast } from "@/components/ui/Toast";
import { DocumentView } from "./DocumentView";
import { DocumentWarnings } from "./Warnings";
import { makeDetail, makeDoc, makeItem, makeReceipt } from "./fixtures";

async function detailFromMock(id: string): Promise<DocumentDetail> {
  const srv = createMockServer({ staticDemo: false, latency: 0 });
  srv.openAllMail();
  const res = await srv.handle("GET", `/documents/${id}`, new URLSearchParams(), undefined);
  return (await res.json()) as DocumentDetail;
}

function client() {
  const qc = makeTestQueryClient();
  qc.setQueryData(qk.rules, []);
  return qc;
}

let fetchSpy: ReturnType<typeof vi.fn>;
beforeEach(() => {
  fetchSpy = vi.fn(async () => new Response(JSON.stringify({}), { status: 200, headers: { "Content-Type": "application/json" } }));
  vi.stubGlobal("fetch", fetchSpy);
});
afterEach(() => {
  vi.unstubAllGlobals();
});

describe("Document viewer — tax assessment (phone photo, Einspruch)", () => {
  it("shows the verdict: what, what to do, by when (+ Why this date?), if ignored and the objection draft", async () => {
    const detail = await detailFromMock("doc_tax");
    const { container } = renderWithProviders(<DocumentView detail={detail} />, { client: client() });
    const verdict = screen.getByRole("article", { name: "Income tax assessment 2025" });
    expect(within(verdict).getByText("Tax assessment")).toBeInTheDocument();
    expect(within(verdict).getByText(/Decide whether to object/)).toBeInTheDocument();
    expect(within(verdict).getByText("Wed 21 Oct")).toBeInTheDocument();
    // the app's one countdown formatter, as in the to-do list and on Today (not "in 23 days" here,
    // "in 3 weeks" everywhere else)
    expect(within(verdict).getByText("in 3 weeks")).toBeInTheDocument();
    expect(within(verdict).getByRole("button", { name: /Why this date\?/ })).toBeInTheDocument();
    expect(within(verdict).getByText(/can hardly be changed/)).toBeInTheDocument();
    // an objection that may ask to suspend payment opens the composer, which asks
    expect(within(verdict).getByRole("link", { name: "Draft objection" })).toHaveAttribute("href", "/letters?kind=objection&doc=doc_tax");
    expect(within(verdict).queryByRole("button", { name: /^Pay/ })).toBeNull();
    expect(within(verdict).getByText(/Not legal advice/)).toBeInTheDocument();
    // explained simply with the German term explained
    const explained = screen.getByRole("region", { name: "Explained simply" });
    expect(within(explained).getByText("Einspruch", { selector: "[lang=de]" })).toBeInTheDocument();
    // provenance
    expect(screen.getByText(/Read by Claude on .* from a photo, 2 pages/)).toBeInTheDocument();
    assertNoRawEnumsInElement(container);
  });

  it("opens the receipt with the plain sentence first and the rules on demand", async () => {
    const detail = await detailFromMock("doc_tax");
    renderWithProviders(<DocumentView detail={detail} />, { client: client() });
    const user = userEvent.setup();
    await user.click(within(screen.getByRole("article")).getByRole("button", { name: /Why this date\?/ }));
    const pop = await screen.findByRole("dialog", { name: "Why this date?" });
    expect(within(pop).getByText(/counts as delivered on Sat 19 Sep/)).toBeInTheDocument();
    expect(within(pop).getByText(/Medium confidence/)).toBeInTheDocument();
    // the rules are there for "Show the rules" to point at, but hidden until asked for
    expect(within(pop).getByText("§ 122 Abs. 2 Nr. 1 AO")).not.toBeVisible();
    const show = within(pop).getByRole("button", { name: "Show the rules" });
    expect(show).toHaveAttribute("aria-expanded", "false");
    await user.click(show);
    expect(within(pop).getByText("§ 122 Abs. 2 Nr. 1 AO")).toBeVisible();
    // the chevron turns with the state
    expect(within(pop).getByRole("button", { name: "Hide the rules" }).className).toContain("[&_svg]:rotate-180");
    expect(within(pop).getByText(/Germany \+ North Rhine-Westphalia/)).toBeInTheDocument();
    expect(within(pop).getByText(/Not legal advice/)).toBeInTheDocument();
  });

  it("clicking where a fact was found shows what the AI read from the photo", async () => {
    const detail = await detailFromMock("doc_tax");
    renderWithProviders(<DocumentView detail={detail} />, { client: client() });
    const user = userEvent.setup();
    const facts = screen.getByRole("region", { name: "Key facts" });
    await user.click(within(facts).getAllByRole("button", { name: /Read by AI from the photo/ })[0]!);
    const callout = await screen.findByRole("status", { name: "" });
    expect(within(callout).getByText(/Erstattung 324,00 EUR/)).toBeInTheDocument();
    expect(within(callout).getByText(/Worth comparing with the paper letter/)).toBeInTheDocument();
    // the matching highlight on the page is pressed
    expect(screen.getByRole("button", { name: /^Refund: €324\.00/, pressed: true })).toBeInTheDocument();
  });
});

describe("Document viewer — the arrival day's name", () => {
  it("names a court order's one date 'delivered', as its question and receipts do", () => {
    const dates = { doc_date: "2026-09-10", received_date: "2026-09-12" };
    const court = makeDetail({ document: makeDoc({ kind: "court_payment_order", title: "Mahnbescheid", ...dates }) });
    const { unmount } = renderWithProviders(<DocumentView detail={court} />, { client: client() });
    const verdict = screen.getByRole("article", { name: "Mahnbescheid" });
    expect(verdict).toHaveTextContent(/Letter of .+, delivered /);
    expect(verdict).not.toHaveTextContent(/arrived/);
    unmount();
    const letter = makeDetail({ document: makeDoc({ kind: "other", title: "A letter", ...dates }) });
    renderWithProviders(<DocumentView detail={letter} />, { client: client() });
    expect(screen.getByRole("article", { name: "A letter" })).toHaveTextContent(/Letter of .+, arrived /);
  });

  it("doesn't ask for a delivery day the letter states, and takes another one when asked to", async () => {
    const spec = { type: "relative" as const, anchor: "receipt" as const, amount: 2, unit: "weeks" as const, nature: "objection" as const, text: "", anchor_date: "2026-09-12", date: null, time: null, legal_basis: null, delivery_rule: "none" as const, shift_rule: "auto" as const };
    const summary = "Two weeks after delivery on Sat 12 Sep 2026 (as stated on the letter) is Sat 26 Sep 2026, so the deadline moves to Mon 28 Sep 2026.";
    const item = makeItem({ title: "Object to the fine", kind: "deadline", due_date: "2026-09-28", date_spec: spec, computation: makeReceipt({ due_date: "2026-09-28", summary }) });
    const detail = makeDetail({ document: makeDoc({ kind: "fine", title: "Bußgeldbescheid", doc_date: "2026-09-10", received_date: null }), items: [item] });
    renderWithProviders(<DocumentView detail={detail} />, { client: client() });
    expect(screen.getByRole("article", { name: "Bußgeldbescheid" })).toHaveTextContent("Counted from delivery on Sat 12 Sep 2026, as the letter states.");
    expect(screen.queryByLabelText("Arrival date")).toBeNull();
    Element.prototype.scrollIntoView = vi.fn(); // not in jsdom
    await userEvent.setup().click(screen.getByRole("button", { name: "Not right? Enter the day" }));
    expect(screen.getByLabelText("Arrival date")).toHaveFocus();
    expect(screen.getByLabelText("Arrival date")).toHaveValue("");
  });

  it("keeps the question when another to-do leads, or an operating-cost statement's card wants the day", () => {
    const spec = { type: "relative" as const, anchor: "receipt" as const, amount: 12, unit: "months" as const, nature: "objection" as const, text: "", anchor_date: null, date: null, time: null, legal_basis: null, delivery_rule: "none" as const, shift_rule: "auto" as const };
    const summary = "12 months after delivery on Mon 4 Jan 2027 (as stated on the letter) is Tue 4 Jan 2028.";
    const check = makeItem({ id: "itm_c", title: "Check the statement", kind: "deadline", due_date: "2028-01-04", date_spec: spec, computation: makeReceipt({ due_date: "2028-01-04", summary }) });
    const pay = makeItem({ id: "itm_p", title: "Pay the back-payment", kind: "payment", due_date: "2027-01-31", priority: "high", amount: 120 });
    const document = makeDoc({ kind: "utility_bill", title: "Statement", doc_date: "2026-12-29", received_date: null });
    const says = /The letter says Mon 4 Jan 2027, so we count from that day/;
    const { unmount } = renderWithProviders(<DocumentView detail={makeDetail({ document, items: [pay, check] })} />, { client: client() });
    expect(screen.getByText(says)).toBeInTheDocument();
    unmount();
    const advice = { kind: "operating_costs" as const, title: "Operating-cost statement", summary: "", urgent: false, steps: [], facts: [], help: [], rule_ids: [], draft_kind: null };
    const wanted = makeDetail({ document, items: [check], advice: advice as unknown as DocumentDetail["advice"] });
    renderWithProviders(<DocumentView detail={wanted} />, { client: client() });
    expect(screen.getByText(says)).toBeInTheDocument();
  });
});

describe("Document viewer — the online demo's own note", () => {
  it("shows a re-filed letter's demo note at the top of the verdict, not under Please check", () => {
    const note = "Online demo: the dates and to-dos on this page are still those of the kind it was read as, “Payment reminder”.";
    const detail = makeDetail({ document: makeDoc({ kind: "enforcement_order", title: "Mahnbescheid", warnings: [note, "Check the amount."] }) });
    renderWithProviders(<DocumentView detail={detail} />, { client: client() });
    expect(within(screen.getByRole("article", { name: "Mahnbescheid" })).getByText(note)).toBeInTheDocument();
    expect(screen.getAllByText(note)).toHaveLength(1);
    expect(screen.getByText("Check the amount.")).toBeInTheDocument();
  });
});

describe("Document viewer — suspected scam", () => {
  it("warns loudly, never offers to pay and shows the hidden-text banner", async () => {
    const detail = await detailFromMock("doc_scam");
    const { container } = renderWithProviders(<DocumentView detail={detail} />, { client: client() });
    expect(screen.getByRole("alert", { name: "" })).toHaveTextContent("This looks like a scam — don't pay");
    expect(screen.getByText(/No warning does not mean it is safe/)).toBeInTheDocument();
    expect(screen.getByText("This document contains hidden text aimed at software — we ignored it")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /^Pay/ })).toBeNull();
    // its warning names its own letter only, as the API's does: no genuine letter to compare with
    expect(screen.queryByRole("link", { name: /Compare with your real letter/ })).toBeNull();
    expect(screen.getByText(/don't pay to this account/)).toBeInTheDocument();
    assertNoRawEnumsInElement(container);
  });

  it("lists the signs its Idea counts, and never asks to correct the date of the demand", async () => {
    const base = await detailFromMock("doc_scam");
    const signs = ["The letter contains hidden text that you can't see on the page.", "The IBAN is abroad.", "It threatens enforcement within 48 hours.", "The e-mail domain is not the office's."];
    const demand = base.items.find((i) => i.kind === "payment") ?? base.items[0]!;
    const unsure = { ...demand, grounding: "unverified" as const, status: "open" as const };
    const detail = { ...base, scam_signs: signs, items: base.items.map((i) => (i.id === demand.id ? unsure : i)) };
    renderWithProviders(<DocumentWarnings detail={detail} />, { client: client() });
    const banner = screen.getByRole("alert", { name: "" });
    expect(banner).toHaveTextContent(`The 3 strongest of ${signs.length} warning signs`);
    // the demand: only "not a real to-do" or "it's a real to-do" — no "Correct", no "Change date"
    expect(screen.getByRole("button", { name: "Not a real to-do" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "It's a real to-do" })).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Correct" })).toBeNull();
    expect(screen.queryByRole("button", { name: "Change date" })).toBeNull();
    expect(screen.getByText(/shows signs of a scam: don't pay/)).toBeInTheDocument();
  });
});

describe("warnings & Please check", () => {
  it("asks for advice (no computed date) when the letter can only be challenged in court", () => {
    const d = makeDetail({ document: makeDoc({ remedy: { type: "klage", addressee: "Sozialgericht Musterstadt", period_text: null, form_text: null, quote: null } }) });
    renderWithProviders(<DocumentWarnings detail={d} />, { client: client() });
    expect(screen.getByText(/only be challenged in court — get advice/)).toBeInTheDocument();
    expect(screen.getByRole("link", { name: /Verbraucherzentrale/ })).toHaveAttribute("target", "_blank");
  });

  it("flags unclear objection instructions with the 1-year hint, without claiming it applies", () => {
    const d = makeDetail({ document: makeDoc({ remedy: { type: "unclear", addressee: null, period_text: null, form_text: null, quote: null } }) });
    renderWithProviders(<DocumentWarnings detail={d} />, { client: client() });
    expect(screen.getByText(/couldn't tell how to object/)).toBeInTheDocument();
    expect(screen.getByText(/don't rely on it/)).toBeInTheDocument();
  });

  it("lets the person correct, re-date or dismiss a to-do whose sentence wasn't found", async () => {
    const it1 = makeItem({
      id: "itm_x",
      title: "Pay the back payment",
      due_date: "2026-10-09",
      grounding: "unverified",
      evidence: [{ doc_id: "doc_1", page: null, quote: "bis zum 09.10.2026", grounding: "unverified", value_consistent: true, score: 0.4, boxes: [] }],
    });
    const { container } = renderWithProviders(<DocumentWarnings detail={makeDetail({ items: [it1] })} />, { client: client() });
    expect(screen.getByText("Please check")).toBeInTheDocument();
    expect(screen.getByText("Couldn't find this — please check.")).toBeInTheDocument();
    expect(screen.getByText("“bis zum 09.10.2026”")).toBeInTheDocument();
    const user = userEvent.setup();
    await user.click(screen.getByRole("button", { name: "Not a real to-do" }));
    await waitFor(() => expect(fetchSpy).toHaveBeenCalled());
    const [url, init] = fetchSpy.mock.calls[0]! as [string, RequestInit];
    expect(url).toBe("/api/items/itm_x");
    expect(init.method).toBe("PATCH");
    expect(JSON.parse(String(init.body))).toEqual({ status: "dismissed" });

    await user.click(screen.getByRole("button", { name: "Change date" }));
    const input = screen.getByLabelText(/New date for/);
    await user.clear(input);
    await user.type(input, "2026-10-12");
    await user.click(screen.getByRole("button", { name: "Save date" }));
    await waitFor(() => expect(fetchSpy.mock.calls.some(([, i]) => (i as RequestInit).body === JSON.stringify({ due_date: "2026-10-12" }))).toBe(true));
    assertNoRawEnumsInElement(container);
  });

  it("asks when a letter arrived when the period starts on receipt", async () => {
    const detail = await detailFromMock("doc_parking");
    renderWithProviders(<DocumentWarnings detail={detail} />, { client: client() });
    expect(screen.getByText("When did this letter arrive?")).toBeInTheDocument();
    const user = userEvent.setup();
    await user.click(screen.getByRole("button", { name: "Yesterday" }));
    await user.click(screen.getByRole("button", { name: "Save" }));
    await waitFor(() => expect(fetchSpy).toHaveBeenCalled());
    const [url, init] = fetchSpy.mock.calls[0]! as [string, RequestInit];
    expect(url).toBe("/api/documents/doc_parking");
    expect(JSON.parse(String(init.body))).toEqual({ received_date: "2026-09-27" });
  });

  describe("once the arrival day is saved", () => {
    let success: ReturnType<typeof vi.spyOn> | undefined;
    /** The question beside the verdict's heading, its PATCH held until `answer` is called. */
    async function held() {
      let answer: () => void = () => {};
      fetchSpy.mockImplementation(async (_url: string, init?: RequestInit) => {
        if (init?.method === "PATCH") await new Promise<void>((r) => (answer = r));
        return new Response(JSON.stringify({}), { status: 200, headers: { "Content-Type": "application/json" } });
      });
      // jsdom has no scrollIntoView
      const scrolled = vi.fn();
      Element.prototype.scrollIntoView = scrolled;
      success = vi.spyOn(toast, "success");
      renderWithProviders(
        <>
          <h2 id="verdict-title" tabIndex={-1}>
            Parking fine
          </h2>
          <DocumentWarnings detail={await detailFromMock("doc_parking")} />
          <button type="button">Elsewhere</button>
        </>,
        { client: client() },
      );
      const user = userEvent.setup();
      await user.click(screen.getByRole("button", { name: "Yesterday" }));
      await user.click(screen.getByRole("button", { name: "Save" }));
      await waitFor(() => expect(fetchSpy.mock.calls.some(([, i]) => (i as RequestInit | undefined)?.method === "PATCH")).toBe(true));
      return { answer: () => answer(), scrolled };
    }
    afterEach(() => {
      delete (Element.prototype as Partial<Element>).scrollIntoView;
      success?.mockRestore();
    });

    it("hands focus to the verdict's heading, in view", async () => {
      const { answer, scrolled } = await held();
      answer();
      await waitFor(() => expect(document.getElementById("verdict-title")).toHaveFocus());
      expect(scrolled).toHaveBeenCalled();
    });

    it("leaves someone who went elsewhere while it was saved where they went, and the page where it was", async () => {
      // the heading took focus (and the page scrolled to it) whatever the person had done meanwhile
      const { answer, scrolled } = await held();
      const elsewhere = screen.getByRole("button", { name: "Elsewhere" });
      elsewhere.focus();
      answer();
      await waitFor(() => expect(success).toHaveBeenCalled());
      expect(elsewhere).toHaveFocus();
      expect(scrolled).not.toHaveBeenCalled();
    });
  });

  it("says a late arrival may not move a company's date, and what saving the day did", async () => {
    // the engine still counted from the day the letter usually counts as delivered,
    // but the toast said "Counting from <arrival>, when the letter arrived"
    const gym = await detailFromMock("doc_gym_price");
    const company = { ...gym, party: { ...gym.party!, kind: "company" as const } };
    const item = company.items.find((i) => i.id === "itm_gym_price")!;
    const late = { label: "It arrived on Sun 27 Sep 2026, later than …", date: "2026-09-21", rule_id: "private_sender_late_arrival", citation: null };
    const recomputed = {
      ...company,
      items: [{ ...item, computation: { ...item.computation!, rule_ids: ["private_sender_late_arrival", "bgb_187_1"], steps: [late] } }],
    };
    fetchSpy.mockImplementation(async (url: string, init?: RequestInit) => {
      const body = init?.method === "PATCH" ? company.document : url === "/api/documents/doc_gym_price" ? recomputed : {};
      return new Response(JSON.stringify(body), { status: 200, headers: { "Content-Type": "application/json" } });
    });
    const success = vi.spyOn(toast, "success");
    renderWithProviders(<DocumentWarnings detail={company} />, { client: client() });
    expect(screen.getByText(/unless it took longer than letters usually do: this sender may be an authority/)).toBeInTheDocument();
    const user = userEvent.setup();
    await user.click(screen.getByRole("button", { name: "Yesterday" }));
    await user.click(screen.getByRole("button", { name: "Save" }));
    await waitFor(() => expect(success).toHaveBeenCalled());
    expect(success.mock.calls[0]![1]!.description).toMatch(/^The letter arrived later than letters usually take, so to be safe we still count from Mon 21 Sep/);
    success.mockRestore();
  });

  it("asks a gym's letter's arrival day plainly: it always counts from that day", async () => {
    renderWithProviders(<DocumentWarnings detail={await detailFromMock("doc_gym_price")} />, { client: client() });
    expect(screen.getByText("When did this letter arrive?")).toBeInTheDocument();
    expect(screen.queryByText(/may be an authority/)).toBeNull();
  });

  it("never fills in a day for a dismissal, and says when a letter counts as received", async () => {
    // a dismissal uploaded after a holiday saved "today" — § 4 KSchG runs from Zugang: the day it was put in the letterbox
    const doc = makeDoc({ kind: "dismissal", doc_date: "2026-09-20", received_date: null });
    const item = makeItem({
      kind: "deadline",
      date_spec: { type: "relative", anchor: "receipt", amount: 3, unit: "weeks", nature: "objection" } as never,
      computation: { due_date: "2026-10-11", rule_ids: ["kschg_4", "private_sender_arrival"], steps: [], warnings: [], confidence: "medium", summary: "", holiday_calendar: "", send_by: null, safe_date: null },
    });
    // an employer may be a public body, but a dismissal is a declaration under private law: its three weeks
    // count from the day it really arrived, never capped at the day a letter usually counts as delivered
    const employer = { ...(await detailFromMock("doc_gym_price")).party!, kind: "employer" as const };
    renderWithProviders(<DocumentWarnings detail={makeDetail({ document: doc, items: [item], party: employer })} />, { client: client() });
    expect(screen.getByText(/put in your letterbox or handed to you, even if you\s+were away/)).toBeInTheDocument();
    expect(screen.queryByText(/may be an authority/)).toBeNull();
    expect(screen.getByLabelText("Arrival date")).toHaveValue("");
    expect(screen.getByRole("button", { name: "Save" })).toBeDisabled();
  });

  it("says why a day before the letter's own date can't be saved (WCAG 3.3.1)", async () => {
    const doc = makeDoc({ kind: "invoice", doc_date: "2026-09-23", received_date: null });
    const item = makeItem({ date_spec: { type: "relative", anchor: "receipt", amount: 2, unit: "weeks", nature: "payment" } as never });
    renderWithProviders(<DocumentWarnings detail={makeDetail({ document: doc, items: [item] })} />, { client: client() });
    const input = screen.getByLabelText("Arrival date");
    const user = userEvent.setup();
    await user.clear(input);
    await user.type(input, "2026-09-20");
    const problem = screen.getByText(/before the letter's own date/);
    expect(input).toHaveAttribute("aria-invalid", "true");
    expect(input.getAttribute("aria-describedby")).toBe(problem.id);
    expect(screen.getByRole("button", { name: "Save" })).toBeDisabled();
  });

  it("renders nothing when all is well", () => {
    const { container } = renderWithProviders(<DocumentWarnings detail={makeDetail()} />, { client: client() });
    expect(container.querySelector("section")).toBeNull();
  });
});
