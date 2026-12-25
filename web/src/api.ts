/** The web API, with the types of `view.py`. */

export type Day = string // "2026-12-31"

export type Receipt = {
  title: string
  due: Day | null
  steps: { text: string; day: Day; law: { name: string; url: string } | null }[]
  notes: string[]
  depends_on_arrival: boolean
}

export type Mark = { page: number; left: number; top: number; width: number; height: number }

export type Todo = {
  action: { title: string; detail: string; optional: boolean; quote: string }
  receipt: Receipt | null
  marks: Mark[]
  done: boolean
}

export type Payment = {
  amount: number
  currency: string
  recipient: string
  iban: string | null
  iban_ok: boolean
  reference: string | null
}

type Status = "reading" | "read" | "failed"

export type Letter = {
  id: number
  status: Status
  error: string | null
  language: string
  arrived_on: Day | null
  pages: number
  sender: string
  title: string
  letter_date: Day | null
  summary: string
  todos: Todo[]
  payment: Payment | null
  warnings: string[]
  reply_ideas: string[]
  cost: number
}

export type LetterRow = {
  id: number
  status: Status
  sender: string
  title: string
  next_step: string | null
  due: Day | null
}

async function send(path: string, init?: RequestInit): Promise<Response> {
  const response = await fetch(`/api/letters${path}`, init).catch(() => {
    throw new Error("Ordnung isn't running any more. Start it again, then reload this page.")
  })
  if (response.ok) return response
  const { detail } = await response.json().catch(() => ({ detail: null }))
  throw new Error(typeof detail === "string" ? detail : "That didn't work. Please try again.")
}

const json = (method: string, body: unknown): RequestInit => ({
  method,
  headers: { "Content-Type": "application/json" },
  body: JSON.stringify(body),
})

export const listLetters = async (): Promise<LetterRow[]> => (await send("")).json()

export async function addLetter(files: File[], language: string): Promise<number> {
  const body = new FormData()
  for (const file of files) body.append("files", file)
  body.append("language", language)
  return (await send("", { method: "POST", body })).json()
}

export const getLetter = async (id: number): Promise<Letter> => (await send(`/${id}`)).json()

export const changeLetter = async (
  id: number,
  change: { arrived_on?: Day | null; done?: number[] },
): Promise<Letter> => (await send(`/${id}`, json("PATCH", change))).json()

export const readAgain = (id: number) => send(`/${id}/read`, { method: "POST" })

export const deleteLetter = (id: number) => send(`/${id}`, { method: "DELETE" })

export const pageUrl = (id: number, page: number) => `/api/letters/${id}/pages/${page}`

/** Calls `onDeadline` for each deadline as it is found, then `onDone`. Returns how to stop. */
export function followReading(id: number, onDeadline: (receipt: Receipt) => void, onDone: () => void) {
  const events = new EventSource(`/api/letters/${id}/progress`)
  events.addEventListener("deadline", (event) => onDeadline(JSON.parse(event.data)))
  events.addEventListener("done", () => {
    events.close()
    onDone()
  })
  return () => events.close()
}

/** Writes a reply and calls `onText` with everything written so far. */
export async function writeReply(
  id: number,
  wish: string,
  onText: (text: string) => void,
  signal: AbortSignal,
) {
  const response = await send(`/${id}/reply`, { ...json("POST", { text: wish }), signal })
  let text = ""
  if (!response.body) return
  for await (const part of response.body.pipeThrough(new TextDecoderStream())) {
    text += part
    onText(text)
  }
}
