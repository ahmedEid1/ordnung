import type { Receipt, Todo } from "./api"
import { fromNow, isUrgent, longDate, shortDate } from "./dates"

export function TodoCard({
  todo,
  onToggle,
  onShowQuote,
}: {
  todo: Todo
  onToggle: () => void
  onShowQuote: () => void
}) {
  const { action, receipt, marks, done } = todo
  return (
    <section className={done ? "card done" : "card"}>
      <div className="heading">
        <h3 dir="auto">
          {action.title} {action.optional && <small>your choice</small>}
        </h3>
        <label className="check">
          <input type="checkbox" checked={done} onChange={onToggle} /> Done
        </label>
      </div>
      <p dir="auto">{action.detail}</p>
      {receipt && <ReceiptView receipt={receipt} />}
      {action.quote &&
        (marks.length ? (
          <button type="button" className="quote" onClick={onShowQuote} title="Show it in the letter">
            <q lang="de">{action.quote}</q>
          </button>
        ) : (
          <p className="quote">
            <q lang="de">{action.quote}</q>
            <small>This couldn't be checked automatically. Please compare it with the letter.</small>
          </p>
        ))}
    </section>
  )
}

/** The date, and under it how it came about: a step, the day it leads to, and the law that says so. */
function ReceiptView({ receipt }: { receipt: Receipt }) {
  const { due, steps, notes } = receipt
  return (
    <>
      {due && (
        <p className={isUrgent(due) ? "due urgent" : "due"}>
          <time dateTime={due}>{longDate(due)}</time> <em>{fromNow(due)}</em>
        </p>
      )}
      {steps.length > 1 && (
        <ol className="steps">
          {steps.map((step) => (
            <li key={step.text}>
              <time dateTime={step.day}>{shortDate(step.day)}</time>
              <span>
                {step.text}{" "}
                {step.law?.url ? (
                  <a className="law" href={step.law.url} target="_blank" rel="noreferrer">
                    {step.law.name}
                  </a>
                ) : (
                  step.law?.name
                )}
              </span>
            </li>
          ))}
        </ol>
      )}
      {notes.map((note) => (
        <p className="note" key={note}>
          {note}
        </p>
      ))}
    </>
  )
}
