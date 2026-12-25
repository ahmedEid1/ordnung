import "@fontsource-variable/atkinson-hyperlegible-next"
import "./styles.css"

import { StrictMode, useSyncExternalStore } from "react"
import { createRoot } from "react-dom/client"
import { Home } from "./Home"
import { LetterPage } from "./LetterPage"

const onHashChange = (changed: () => void) => {
  addEventListener("hashchange", changed)
  return () => removeEventListener("hashchange", changed)
}

/** Two pages: `#7` is letter 7, everything else the start page. */
function App() {
  const id = Number(useSyncExternalStore(onHashChange, () => location.hash).slice(1))
  return (
    <>
      <header>
        <a className="logo" href="#home">
          <img src="/logo.svg" alt="" width="28" height="28" /> Ordnung
        </a>
        {id > 0 && <a href="#home">All letters</a>}
      </header>
      {id ? <LetterPage key={id} id={id} /> : <Home />}
    </>
  )
}

const root = document.getElementById("root")
if (root)
  createRoot(root).render(
    <StrictMode>
      <App />
    </StrictMode>,
  )
