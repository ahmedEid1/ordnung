import { useCallback, useEffect, useState } from "react"
import { addLetter, type LetterRow, listLetters } from "./api"
import { dayOfMonth, fromNow, isUrgent, monthAndYear } from "./dates"

const LANGUAGES =
  "English,Deutsch,العربية,Български,Español,فارسی,Français,हिन्दी,Italiano,Polski,Português,Română,Русский,Shqip,Türkçe,Українська,Tiếng Việt,中文".split(
    ",",
  )

export function Home() {
  const [letters, setLetters] = useState<LetterRow[]>()
  const [error, setError] = useState("")

  const load = useCallback(
    () =>
      listLetters()
        .then(setLetters)
        .catch((error: Error) => setError(error.message)),
    [],
  )
  useEffect(() => void load(), [load])

  const reading = letters?.some((letter) => letter.status === "reading")
  useEffect(() => {
    if (!reading) return
    const timer = setInterval(load, 2000)
    return () => clearInterval(timer)
  }, [reading, load])

  return (
    <main className="home">
      <h1>Got a letter? See what it wants, by when, and why.</h1>
      <Upload onError={setError} />
      {error && (
        <p className="error" role="alert">
          {error}
        </p>
      )}
      {letters && letters.length > 0 && (
        <section>
          <div className="heading">
            <h2>Your letters</h2>
            {letters.some((letter) => letter.due) && (
              <a className="button" href="/api/calendar.ics" download="ordnung.ics">
                Put the dates in my calendar
              </a>
            )}
          </div>
          <ul className="letters">
            {letters.map((letter) => (
              <li key={letter.id}>
                <Row letter={letter} />
              </li>
            ))}
          </ul>
        </section>
      )}
      <footer>
        Your letters stay on this computer. Only the Claude API gets them, to read them. Ordnung is no
        substitute for legal advice.
      </footer>
    </main>
  )
}

function Upload({ onError }: { onError: (message: string) => void }) {
  const [language, setLanguage] = useState(() => localStorage.getItem("language") ?? "English")
  const [sending, setSending] = useState(false)
  const [over, setOver] = useState(false)

  async function upload(files: FileList) {
    if (!files.length || sending) return
    setSending(true)
    onError("")
    try {
      location.hash = String(await addLetter([...files], language))
    } catch (error) {
      onError((error as Error).message)
      setSending(false)
    }
  }

  return (
    <div className="upload">
      <label className="language">
        Explain it in{" "}
        <select
          value={language}
          onChange={(event) => {
            setLanguage(event.target.value)
            localStorage.setItem("language", event.target.value)
          }}
        >
          {LANGUAGES.map((name) => (
            <option key={name}>{name}</option>
          ))}
        </select>
      </label>
      <label
        className={over ? "drop over" : "drop"}
        onDragOver={(event) => {
          event.preventDefault()
          setOver(true)
        }}
        onDragLeave={() => setOver(false)}
        onDrop={(event) => {
          event.preventDefault()
          setOver(false)
          upload(event.dataTransfer.files)
        }}
      >
        <input
          type="file"
          multiple
          accept="application/pdf,image/*,.heic"
          disabled={sending}
          onChange={(event) => event.target.files && upload(event.target.files)}
        />
        <strong>{sending ? "Opening your letter…" : "Drop a letter here, or choose it"}</strong>
        <span>A PDF, or photos of its pages. Files you choose together are one letter.</span>
      </label>
    </div>
  )
}

function Row({ letter }: { letter: LetterRow }) {
  const { status, due } = letter
  return (
    <a className="row" href={`#${letter.id}`}>
      {due ? (
        <time className={isUrgent(due) ? "tile urgent" : "tile"} dateTime={due}>
          <b>{dayOfMonth(due)}</b> {monthAndYear(due)}
        </time>
      ) : (
        <span className="tile none">
          {status === "reading" ? "…" : status === "failed" ? "!" : letter.next_step ? "→" : "✓"}
        </span>
      )}
      <span className="what">
        <strong dir="auto">
          {letter.title || (status === "reading" ? "Reading…" : "This letter couldn't be read")}
        </strong>
        <span dir="auto">{letter.sender}</span>
      </span>
      <span className="next" dir="auto">
        {letter.next_step ?? (status === "read" ? "Nothing left to do" : "")}
        {due && <em>{fromNow(due)}</em>}
      </span>
    </a>
  )
}
