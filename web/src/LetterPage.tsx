import { useCallback, useEffect, useState } from "react"
import {
  changeLetter,
  type Day,
  deleteLetter,
  followReading,
  getLetter,
  type Letter,
  type Mark,
  type Payment,
  pageUrl,
  type Receipt,
  readAgain,
} from "./api"
import { longDate, today } from "./dates"
import { Reply } from "./Reply"
import { ReceiptView, TodoCard } from "./TodoCard"

export function LetterPage({ id }: { id: number }) {
  const [letter, setLetter] = useState<Letter>()
  const [error, setError] = useState("")
  const [shown, setShown] = useState<Mark[]>([])

  /** Runs a request that gives back the letter, and shows the letter or what went wrong. */
  const update = useCallback((request: Promise<Letter>) => {
    setError("")
    return request.then(setLetter).catch((error: Error) => setError(error.message))
  }, [])
  const load = useCallback(() => update(getLetter(id)), [id, update])
  useEffect(() => void load(), [load])

  if (!letter) return <main>{error && <Problem text={error} />}</main>

  const toggle = (index: number) => {
    const todos = letter.todos.map((todo, i) => (i === index ? { ...todo, done: !todo.done } : todo))
    setLetter({ ...letter, todos }) // at once, without waiting for the answer
    update(changeLetter(id, { done: todos.flatMap((todo, i) => (todo.done ? i : [])) }))
  }

  return (
    <main className="letter">
      <Pages letter={letter} shown={shown} />
      <article>
        {error && <Problem text={error} />}
        {letter.status === "reading" && <Reading id={id} onDone={load} />}
        {letter.status === "failed" && (
          <Problem text={letter.error ?? ""}>
            <button type="button" onClick={() => update(readAgain(id).then(() => getLetter(id)))}>
              Try again
            </button>
          </Problem>
        )}
        {letter.status === "read" && (
          <>
            <p className="from" dir="auto">
              {letter.sender}
              {letter.letter_date && <> · {longDate(letter.letter_date)}</>}
            </p>
            <h1 dir="auto">{letter.title}</h1>
            <p className="summary" dir="auto">
              {letter.summary}
            </p>
            {letter.warnings.length > 0 && (
              <ul className="warnings">
                {letter.warnings.map((warning) => (
                  <li key={warning} dir="auto">
                    {warning}
                  </li>
                ))}
              </ul>
            )}
            {letter.todos.some((todo) => todo.receipt?.depends_on_arrival) && (
              <Arrival
                day={letter.arrived_on}
                earliest={letter.letter_date}
                onChange={(arrived_on) => update(changeLetter(id, { arrived_on }))}
              />
            )}
            <h2>{letter.todos.length ? "What to do" : "There is nothing you have to do."}</h2>
            {letter.todos.map((todo, index) => (
              <TodoCard
                key={todo.action.title}
                todo={todo}
                onToggle={() => toggle(index)}
                onShowQuote={() => setShown([...todo.marks])}
              />
            ))}
            {letter.payment && <PaymentCard payment={letter.payment} />}
            <Reply letter={letter} />
          </>
        )}
        <footer>
          {letter.cost > 0 && <span>Reading this letter cost ${letter.cost.toFixed(2)}.</span>}
          <button
            type="button"
            className="quiet"
            onClick={() => {
              if (!confirm("Delete this letter and everything about it?")) return
              deleteLetter(id).then(
                () => {
                  location.hash = "home"
                },
                (error: Error) => setError(error.message),
              )
            }}
          >
            Delete this letter
          </button>
        </footer>
      </article>
    </main>
  )
}

function Problem({ text, children }: { text: string; children?: React.ReactNode }) {
  return (
    <div className="error" role="alert">
      <p>{text}</p>
      {children}
    </div>
  )
}

/** The letter's pages; the words an action rests on are marked in yellow. */
function Pages({ letter, shown }: { letter: Letter; shown: Mark[] }) {
  const first = useCallback((mark: HTMLElement | null) => {
    mark?.scrollIntoView({ behavior: "smooth", block: "center" })
  }, [])
  return (
    <div className="pages">
      {Array.from({ length: letter.pages }, (_, index) => index + 1).map((page) => (
        <figure key={page}>
          <img src={pageUrl(letter.id, page)} alt={`Page ${page} of the letter`} />
          {shown.map(
            (mark, index) =>
              mark.page === page && (
                <mark
                  key={`${mark.top} ${mark.left}`}
                  ref={index === 0 ? first : undefined}
                  style={{
                    left: `${mark.left * 100}%`,
                    top: `${mark.top * 100}%`,
                    width: `${mark.width * 100}%`,
                    height: `${mark.height * 100}%`,
                  }}
                />
              ),
          )}
        </figure>
      ))}
    </div>
  )
}

/** What is known while Claude is still reading: each deadline appears as soon as it is worked out. */
function Reading({ id, onDone }: { id: number; onDone: () => void }) {
  const [receipts, setReceipts] = useState<Receipt[]>([])
  useEffect(() => {
    setReceipts([])
    return followReading(id, (receipt) => setReceipts((found) => [...found, receipt]), onDone)
  }, [id, onDone])
  return (
    <div aria-live="polite">
      <h1 className="busy">Reading your letter…</h1>
      <p className="summary">
        This can take a minute. Each deadline shows up here as soon as it is worked out.
      </p>
      {receipts.map((receipt, index) => (
        // biome-ignore lint/suspicious/noArrayIndexKey: the list only grows
        <section className="card" key={index}>
          <h3>{receipt.title}</h3>
          <ReceiptView receipt={receipt} />
        </section>
      ))}
    </div>
  )
}

function Arrival(props: { day: Day | null; earliest: Day | null; onChange: (day: Day | null) => void }) {
  return (
    <label className="arrival">
      <span>
        <strong>When did it arrive?</strong> Your answer changes a deadline below.
      </span>
      <input
        type="date"
        defaultValue={props.day ?? ""}
        min="2000-01-01"
        max={today()}
        onChange={(event) => event.target.validity.valid && props.onChange(event.target.value || null)}
      />
    </label>
  )
}

function PaymentCard({ payment }: { payment: Payment }) {
  const amount = new Intl.NumberFormat("en-GB", { minimumFractionDigits: 2 }).format(payment.amount)
  const rows: [string, string | null][] = [
    ["Amount", `${amount} ${payment.currency}`],
    ["To", payment.recipient],
    ["Account (IBAN)", payment.iban],
    ["Reference", payment.reference],
  ]
  return (
    <section className="card">
      <h3>Payment details</h3>
      <dl>
        {rows.map(
          ([name, value]) =>
            value && (
              <div key={name}>
                <dt>{name}</dt>
                <dd>{value}</dd>
                <button type="button" className="quiet" onClick={() => navigator.clipboard.writeText(value)}>
                  Copy
                </button>
              </div>
            ),
        )}
      </dl>
      {payment.iban && !payment.iban_ok && (
        <p className="note">
          This account number can't be right: a digit is wrong. Compare it with the letter.
        </p>
      )}
    </section>
  )
}
