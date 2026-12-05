"use client"
import * as React from "react"
const KEY = "aa.font-size"
export function readFontSize(): "standard" | "large" {
  try {
    return localStorage.getItem(KEY) === "large" ? "large" : "standard"
  } catch {
    return "standard"
  }
}
export function setFontSize(value: "standard" | "large") {
  try {
    localStorage.setItem(KEY, value)
  } catch {
    /* The current page still applies the requested size. */
  }
  document.documentElement.dataset.aaFont = value
  window.dispatchEvent(new Event("aa:font-size"))
}
export function useFontSize() {
  const [size, setSize] = React.useState<"standard" | "large">("standard")
  React.useEffect(() => {
    const read = () => {
      const value = readFontSize()
      setSize(value)
      document.documentElement.dataset.aaFont = value
    }
    read()
    window.addEventListener("aa:font-size", read)
    window.addEventListener("storage", read)
    return () => {
      window.removeEventListener("aa:font-size", read)
      window.removeEventListener("storage", read)
    }
  }, [])
  return [size, setFontSize] as const
}
