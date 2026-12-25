import { useEffect, useRef, useState } from "react"
import { type Letter, writeReply } from "./api"

const SEPARATOR = /\n-{3,}\s*\n?/

export function Reply({ letter }: { letter: Letter }) {
  const [wish, setWish] = useState("")
  const [text, setText] = useState("")
  const [explanation, setExplanation] = useState("")
  const [writing, setWriting] = useState(false)
  const [error, setError] = useState("")
  const request = useRef<AbortController>(null)
  useEffect(() => () => request.current?.abort(), [])

  async function write() {
    request.current = new AbortController()
    setWriting(true)
    setError("")
    try {
      await writeReply(
        letter.id,
        wish,
        (written) => {
          const [german = "", explained = ""] = written.split(SEPARATOR)
          setText(german.trim())
          setExplanation(explained.trim())
        },
        request.current.signal,
      )
    } catch (error) {
      setError((error as Error).message)
    }
    setWriting(false)
  }

  return (
    <section className="reply">
      <h2>Write back</h2>
      <form
        onSubmit={(event) => {
          event.preventDefault()
          write()
        }}
      >
        <div className="ideas">
          {letter.reply_ideas.map((idea) => (
            <button type="button" key={idea} dir="auto" onClick={() => setWish(idea)}>
              {idea}
            </button>
          ))}
        </div>
        <textarea
          rows={2}
          dir="auto"
          value={wish}
          required
          aria-label="What do you want to say?"
          placeholder="What do you want to say? Any language is fine."
          onChange={(event) => setWish(event.target.value)}
        />
        <button type="submit" className="primary" disabled={writing}>
          {writing ? "Writing…" : "Write it in German"}
        </button>
      </form>
      {error && (
        <p className="error" role="alert">
          {error}
        </p>
      )}
      {text && (
        <>
          <textarea
            className="paper"
            lang="de"
            aria-label="Your reply in German"
            value={text}
            readOnly={writing}
            onChange={(event) => setText(event.target.value)}
          />
          {explanation && (
            <p dir="auto" className="summary">
              {explanation}
            </p>
          )}
          {/* A letter that broke off has no explanation: it must not look ready to send. */}
          {!writing && (explanation || !error) && (
            <div className="ideas">
              <button type="button" onClick={() => navigator.clipboard.writeText(text)}>
                Copy
              </button>
              <button type="button" onClick={() => print()}>
                Print
              </button>
            </div>
          )}
          <pre className="print">{text}</pre>
        </>
      )}
    </section>
  )
}
