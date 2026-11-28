"use client"
import { UserButton, useClerk, useUser } from "@clerk/nextjs"
import { LogOut } from "lucide-react"

export function UserMenu() {
  const { user } = useUser()
  const { signOut } = useClerk()
  const role = String(user?.publicMetadata?.role ?? "")
  return (
    <div className="flex items-center gap-3 rounded-xl p-2">
      <UserButton />
      <div className="min-w-0 flex-1 leading-tight group-data-[collapsible=icon]:hidden">
        <div className="truncate text-sm font-medium">{user?.fullName ?? user?.primaryEmailAddress?.emailAddress ?? "Signing in…"}</div>
        <div className="truncate text-xs text-muted-foreground capitalize">{role || "no role yet"}</div>
      </div>
      <button
        type="button" aria-label="Sign out" title="Sign out"
        onClick={() => signOut({ redirectUrl: "/sign-in" })}
        className="rounded-lg p-2 text-muted-foreground hover:bg-muted hover:text-foreground group-data-[collapsible=icon]:hidden"
      >
        <LogOut className="size-4" />
      </button>
    </div>
  )
}
