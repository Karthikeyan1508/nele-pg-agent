"use client"
import Link from "next/link"
import { usePathname } from "next/navigation"
import { Activity, BedDouble, Building2, CalendarDays, ChevronsUpDown, LayoutDashboard, LogOut, Briefcase, MessageCircle, PhoneIncoming, UserPlus, Users } from "lucide-react"
import { PersonAvatar } from "@/components/person-avatar"
import {
  Sidebar, SidebarContent, SidebarFooter, SidebarGroup, SidebarGroupContent, SidebarGroupLabel, SidebarHeader,
  SidebarMenu, SidebarMenuBadge, SidebarMenuButton, SidebarMenuItem, SidebarRail,
} from "@/components/ui/sidebar"
import { UserMenu } from "@/components/user-menu"
import { Config, useApi } from "@/lib/api"
import { CLERK_ON } from "@/lib/clerk"
import { cn } from "@/lib/utils"

const GROUPS = [
  { label: "Dashboard", items: [{ href: "/", label: "Overview", icon: LayoutDashboard }] },
  { label: "Property", items: [
    { href: "/tenants", label: "Tenants", icon: Users },
    { href: "/onboarding", label: "Onboarding", icon: UserPlus },
    { href: "/enquiries", label: "Enquiries", icon: PhoneIncoming },
    { href: "/offboarding", label: "Move-outs", icon: LogOut },
    { href: "/rooms", label: "Rooms", icon: BedDouble },
    { href: "/ledger", label: "Rent ledger", icon: CalendarDays },
    { href: "/employees", label: "Employees", icon: Briefcase },
  ] },
  { label: "Assistant", items: [
    { href: "/whatsapp", label: "WhatsApp agent", icon: MessageCircle },
    { href: "/activity", label: "Activity log", icon: Activity },
  ] },
]

function Dot({ on, label, hint }: { on: boolean; label: string; hint: string }) {
  return (
    <div className="flex items-center justify-between text-xs">
      <span className="flex items-center gap-2 text-sidebar-foreground/80">
        <span className={cn("size-2 rounded-full", on ? "bg-emerald-500" : "bg-amber-400")} />{label}
      </span>
      <span className="text-muted-foreground">{hint}</span>
    </div>
  )
}

export function AppSidebar() {
  const path = usePathname()
  const { data: cfg } = useApi<Config>("/config", 30000)
  const { data: late } = useApi<{ dues: unknown[] }>("/dues?all=0", 10000)
  const { data: onb } = useApi<{ status: string }[]>("/onboarding", 10000)
  const waiting = onb?.filter((o) => o.status === "submitted").length ?? 0
  const { data: off } = useApi<{ status: string }[]>("/offboarding", 10000)
  const moveOuts = off?.filter((o) => ["accepted", "disputed"].includes(o.status)).length ?? 0
  const { data: enq } = useApi<{ status: string }[]>("/enquiries", 10000)
  const newEnq = enq?.filter((e) => e.status === "new").length ?? 0
  const badge = (href: string) => (href === "/enquiries" && newEnq ? String(newEnq) : href === "/tenants" && late?.dues.length ? String(late.dues.length) : href === "/onboarding" && waiting ? String(waiting) : href === "/offboarding" && moveOuts ? String(moveOuts) : null)

  return (
    <Sidebar collapsible="icon">
      <SidebarHeader className="p-3 group-data-[collapsible=icon]:p-2">
        <div className="flex min-h-13 w-full items-center gap-3 rounded-xl border bg-sidebar px-2.5 py-2 shadow-xs transition-all group-data-[collapsible=icon]:min-h-0 group-data-[collapsible=icon]:justify-center group-data-[collapsible=icon]:border-transparent group-data-[collapsible=icon]:bg-transparent group-data-[collapsible=icon]:p-0 group-data-[collapsible=icon]:shadow-none">
          <div className="flex size-9 shrink-0 items-center justify-center rounded-lg bg-primary text-primary-foreground shadow-sm"><Building2 className="size-[18px]" /></div>
          <div className="min-w-0 flex-1 leading-tight group-data-[collapsible=icon]:hidden">
            <div className="truncate text-sm font-semibold tracking-tight">Sai Residency</div>
            <div className="mt-0.5 truncate text-xs text-muted-foreground">36 beds</div>
          </div>
          <ChevronsUpDown className="size-4 shrink-0 text-muted-foreground group-data-[collapsible=icon]:hidden" />
        </div>
      </SidebarHeader>
      <SidebarContent className="px-2 py-2">
        {GROUPS.map((g) => (
          <SidebarGroup key={g.label}>
            <SidebarGroupLabel className="text-[11px] font-medium uppercase tracking-wider">{g.label}</SidebarGroupLabel>
            <SidebarGroupContent>
              <SidebarMenu className="gap-1">
                {g.items.map(({ href, label, icon: Icon }) => (
                  <SidebarMenuItem key={href}>
                    <SidebarMenuButton
                      size="lg" tooltip={label} render={<Link href={href} />}
                      isActive={href === "/" ? path === "/" : path.startsWith(href)}
                      className="h-10 rounded-xl px-3 data-active:bg-primary/10 data-active:font-medium data-active:text-primary"
                    >
                      <Icon className="size-[18px]" /><span>{label}</span>
                    </SidebarMenuButton>
                    {badge(href) && <SidebarMenuBadge className="rounded-full bg-red-100 text-red-700 dark:bg-red-950 dark:text-red-300">{badge(href)}</SidebarMenuBadge>}
                  </SidebarMenuItem>
                ))}
              </SidebarMenu>
            </SidebarGroupContent>
          </SidebarGroup>
        ))}
      </SidebarContent>
      <SidebarFooter className="gap-3 p-3">
        <div className="space-y-2 rounded-xl border bg-card p-3 group-data-[collapsible=icon]:hidden">
          <div className="text-[11px] font-medium uppercase tracking-wider text-muted-foreground">Connections</div>
          <Dot on={!!cfg?.whatsapp} label="WhatsApp" hint={cfg?.whatsapp ? "Live" : "Off"} />
          <Dot on={!!(cfg?.voice || cfg?.twilio)} label="Phone calls" hint={cfg?.voice ? "ElevenLabs" : cfg?.twilio ? "Twilio" : "Simulated"} />
          <Dot on={!!cfg && !cfg.mock_payments} label="Payments" hint={cfg && !cfg.mock_payments ? "Live" : "Mock"} />
        </div>
        {CLERK_ON ? <UserMenu /> : (
          <div className="flex items-center gap-3 rounded-xl p-2">
            <PersonAvatar name="Owner" className="size-9" />
            <div className="min-w-0 leading-tight group-data-[collapsible=icon]:hidden">
              <div className="truncate text-sm font-medium">Property owner</div>
              <div className="truncate text-xs text-muted-foreground">+91 {cfg?.owner_phone ?? "—"}</div>
            </div>
          </div>
        )}
      </SidebarFooter>
      <SidebarRail />
    </Sidebar>
  )
}
