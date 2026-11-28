"use client"
import { usePathname } from "next/navigation"
import { useUser } from "@clerk/nextjs"
import { AppSidebar } from "@/components/app-sidebar"
import { AppHeader } from "@/components/app-header"
import { SidebarInset, SidebarProvider } from "@/components/ui/sidebar"
import { CLERK_ON } from "@/lib/clerk"

// Signed-in users who have no role yet (or are tenants) can sign in but the backend refuses their data.
function NoRole() {
  const { user, isLoaded } = useUser()
  const role = String(user?.publicMetadata?.role ?? "")
  if (!isLoaded || role === "owner" || role === "staff") return null
  return (
    <div className="rounded-xl border border-amber-300 bg-amber-50 p-4 text-sm text-amber-900">
      Your account has no access yet. Ask the owner to set your role to owner or staff in Clerk.
    </div>
  )
}

export function AppShell({ children }: { children: React.ReactNode }) {
  const path = usePathname()
  if (path.startsWith("/sign-in") || path.startsWith("/sign-up")) return <main className="p-4">{children}</main>
  return (
    <SidebarProvider>
      <AppSidebar />
      <SidebarInset>
        <AppHeader />
        <main className="mx-auto w-full max-w-7xl flex-1 space-y-8 p-4 md:p-8">
          {CLERK_ON && <NoRole />}
          {children}
        </main>
      </SidebarInset>
    </SidebarProvider>
  )
}
