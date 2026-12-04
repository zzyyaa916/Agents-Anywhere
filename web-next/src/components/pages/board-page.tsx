"use client"

import { TaskBoard } from "@/components/task-board"
import { ScheduledJobs } from "@/components/scheduled-jobs"
import { useWorkspace } from "@/components/workspace-context"
import { useAuth } from "@/components/auth/auth-context"

export function BoardPage() {
  const { navigate } = useWorkspace()
  const { session } = useAuth()
  return <TaskBoard token={session?.accessToken ?? ""} close={() => navigate("home")} />
}

export function TasksPage() {
  const { navigate } = useWorkspace()
  const { session } = useAuth()
  return <ScheduledJobs token={session?.accessToken ?? ""} close={() => navigate("home")} />
}
