"use client"

import * as React from "react"

/**
 * A-12: every file channel request is bound to the session whose granted
 * directories it may touch. Session views provide the id; pickers that only
 * choose a working directory run outside any provider (directory names only).
 */
const FileAccessSessionContext = React.createContext<string | null>(null)

export function FileAccessSessionProvider({ sessionId, children }: { sessionId: string | null; children: React.ReactNode }) {
  return <FileAccessSessionContext.Provider value={sessionId}>{children}</FileAccessSessionContext.Provider>
}

export function useFileAccessSessionId(): string | null {
  return React.useContext(FileAccessSessionContext)
}
