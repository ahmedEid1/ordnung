import type { Day } from "./api"

const at = (day: Day) => new Date(`${day}T12:00`)
const format = (options: Intl.DateTimeFormatOptions) => {
  const formatter = new Intl.DateTimeFormat("en-GB", options)
  return (day: Day) => formatter.format(at(day))
}

export const dayOfMonth = format({ day: "numeric" })
export const monthAndYear = format({ month: "short", year: "numeric" })
export const longDate = format({ weekday: "long", day: "numeric", month: "long", year: "numeric" })
export const shortDate = format({ weekday: "short", day: "numeric", month: "short" })

export const today = (): Day => new Date().toLocaleDateString("sv") // the Swedish way to write a date is ISO 8601

export const daysUntil = (day: Day) => Math.round((at(day).getTime() - at(today()).getTime()) / 86_400_000)

export function fromNow(day: Day) {
  const days = daysUntil(day)
  if (days < 0) return days === -1 ? "yesterday" : `${-days} days ago`
  return ["today", "tomorrow"][days] ?? `in ${days} days`
}

/** Due within a week, or already past. */
export const isUrgent = (day: Day) => daysUntil(day) <= 7
