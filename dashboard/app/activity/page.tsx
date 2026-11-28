"use client"

import { useState } from "react"
import { Banknote, ChevronDown, ClipboardList, PhoneCall, ReceiptText, ShieldCheck, Wrench } from "lucide-react"

import { PageHeader } from "@/components/page-header"
import { PersonAvatar } from "@/components/person-avatar"
import { StatusBadge } from "@/components/status-badge"
import { TranscriptDisclosure } from "@/components/transcript-disclosure"
import { Badge } from "@/components/ui/badge"
import { Button } from "@/components/ui/button"
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card"
import { Input } from "@/components/ui/input"
import { Skeleton } from "@/components/ui/skeleton"
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs"
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table"
import { Config, LANG, inr, monthLabel, post, useApi } from "@/lib/api"

type Activity = {
  payments: { id: number; name: string; room: string; month: string; amount: number; paid: number; method: string; status: string; paid_ts: string | null; ts: string; txn_id: string | null; receipt_no: string | null }[]
  payouts: { id: number; payee: string; amount: number; reason: string; kind: string; status: string; day: string }[]
  tickets: { id: number; name: string; room: string; issue: string; status: string; ts: string }[]
  calls: { id: number; name: string; room: string; language: string; status: string; outcome: string | null; ts: string; transcript: string | null; reason: string | null; promise_date: string | null }[]
  audit: { ts: string; actor: string; action: string; payload: string }[]
}

function EmptyRow({ colSpan, label }: { colSpan: number; label: string }) {
  return <TableRow><TableCell colSpan={colSpan} className="h-32 text-center text-muted-foreground">{label}</TableCell></TableRow>
}

function AuditDetails({ payload }: { payload: string }) {
  return (
    <details className="group max-w-xl">
      <summary className="flex w-fit cursor-pointer list-none items-center gap-1.5 text-sm font-medium text-primary hover:underline [&::-webkit-details-marker]:hidden">
        View details <ChevronDown className="size-3.5 transition-transform group-open:rotate-180" />
      </summary>
      <pre className="mt-2 max-h-52 overflow-auto whitespace-pre-wrap break-all rounded-lg bg-muted/60 p-3 text-xs leading-5 text-muted-foreground">{payload}</pre>
    </details>
  )
}

function ActivityHeader({ icon: Icon, title, description, tone }: { icon: React.ElementType; title: string; description: string; tone: string }) {
  return (
    <CardHeader className="border-b">
      <div className="flex items-center gap-3">
        <div className={`flex size-10 shrink-0 items-center justify-center rounded-xl ${tone}`}><Icon className="size-5" /></div>
        <div><CardTitle>{title}</CardTitle><CardDescription>{description}</CardDescription></div>
      </div>
    </CardHeader>
  )
}

export default function ActivityPage() {
  const { data: a, reload } = useApi<Activity>("/activity", 4000)
  const { data: cfg } = useApi<Config>("/config")
  const [said, setSaid] = useState<Record<number, string>>({})

  if (!a) return <div className="space-y-6"><Skeleton className="h-16 w-72" /><Skeleton className="h-12 w-full rounded-xl" /><Skeleton className="h-96 w-full rounded-xl" /></div>

  const say = async (id: number) => {
    await post(`/dev/simulate-call/${id}?said=${encodeURIComponent(said[id] ?? "")}`)
    setSaid({ ...said, [id]: "" })
    reload()
  }

  return (
    <>
      <PageHeader title="Activity log" description="A clear record of money, maintenance and communication" />

      <Tabs defaultValue="payments">
        <TabsList variant="line" className="overflow-x-auto">
          <TabsTrigger value="payments">Rent payments</TabsTrigger>
          <TabsTrigger value="payouts">Payouts</TabsTrigger>
          <TabsTrigger value="tickets">Tickets</TabsTrigger>
          <TabsTrigger value="calls">Calls</TabsTrigger>
          <TabsTrigger value="audit">Audit log</TabsTrigger>
        </TabsList>

        <Card className="mt-4 overflow-hidden">
          <TabsContent value="payments">
            <ActivityHeader icon={ReceiptText} title="Rent payments" description="Payment links, receipts and settlement status" tone="bg-emerald-100 text-emerald-700 dark:bg-emerald-950 dark:text-emerald-300" />
            <CardContent className="px-0">
              <Table>
                <TableHeader><TableRow><TableHead>When</TableHead><TableHead>Tenant</TableHead><TableHead>For month</TableHead><TableHead>Amount</TableHead><TableHead>Payment</TableHead><TableHead>Status</TableHead><TableHead>Receipt</TableHead></TableRow></TableHeader>
                <TableBody>
                  {a.payments.map((p) => (
                    <TableRow key={p.id}>
                      <TableCell className="whitespace-nowrap text-muted-foreground">{p.paid_ts ?? p.ts}</TableCell>
                      <TableCell><div className="flex items-center gap-3"><PersonAvatar name={p.name} className="size-9" /><div><p className="font-medium">{p.name}</p><p className="text-xs text-muted-foreground">Room {p.room}</p></div></div></TableCell>
                      <TableCell>{monthLabel(p.month)}</TableCell>
                      <TableCell className="font-semibold tabular-nums">{inr(p.paid || p.amount)}</TableCell>
                      <TableCell><p className="text-sm font-medium uppercase">{p.method}</p><p className="max-w-44 truncate font-mono text-xs text-muted-foreground">{p.txn_id ?? "No transaction ID"}</p></TableCell>
                      <TableCell><StatusBadge status={p.status} /></TableCell>
                      <TableCell>{p.receipt_no ? <a className="font-medium text-primary underline-offset-4 hover:underline" target="_blank" rel="noreferrer" href={`/api/receipt/${p.receipt_no}`}>{p.receipt_no}</a> : <span className="text-muted-foreground">—</span>}</TableCell>
                    </TableRow>
                  ))}
                  {!a.payments.length && <EmptyRow colSpan={7} label="No rent payment activity yet." />}
                </TableBody>
              </Table>
            </CardContent>
          </TabsContent>

          <TabsContent value="payouts">
            <ActivityHeader icon={Banknote} title="Payouts" description="Outgoing payments to staff and vendors" tone="bg-violet-100 text-violet-700 dark:bg-violet-950 dark:text-violet-300" />
            <CardContent className="px-0">
              <Table>
                <TableHeader><TableRow><TableHead>Date</TableHead><TableHead>Payee</TableHead><TableHead>Purpose</TableHead><TableHead>Type</TableHead><TableHead>Amount</TableHead><TableHead>Status</TableHead></TableRow></TableHeader>
                <TableBody>
                  {a.payouts.map((p) => <TableRow key={p.id}><TableCell className="text-muted-foreground">{p.day}</TableCell><TableCell className="font-medium">{p.payee}</TableCell><TableCell>{p.reason}</TableCell><TableCell><Badge variant="outline" className="capitalize">{p.kind}</Badge></TableCell><TableCell className="font-semibold tabular-nums">{inr(p.amount)}</TableCell><TableCell><StatusBadge status={p.status} /></TableCell></TableRow>)}
                  {!a.payouts.length && <EmptyRow colSpan={6} label="No payout activity yet." />}
                </TableBody>
              </Table>
            </CardContent>
          </TabsContent>

          <TabsContent value="tickets">
            <ActivityHeader icon={Wrench} title="Maintenance tickets" description="Issues reported by tenants and their current status" tone="bg-amber-100 text-amber-700 dark:bg-amber-950 dark:text-amber-300" />
            <CardContent className="px-0">
              <Table>
                <TableHeader><TableRow><TableHead>Raised</TableHead><TableHead>Tenant</TableHead><TableHead>Issue</TableHead><TableHead>Status</TableHead></TableRow></TableHeader>
                <TableBody>
                  {a.tickets.map((k) => <TableRow key={k.id}><TableCell className="whitespace-nowrap text-muted-foreground">{k.ts}</TableCell><TableCell><div className="flex items-center gap-3"><PersonAvatar name={k.name} className="size-9" /><div><p className="font-medium">{k.name}</p><p className="text-xs text-muted-foreground">Room {k.room}</p></div></div></TableCell><TableCell className="max-w-xl whitespace-normal">{k.issue}</TableCell><TableCell><StatusBadge status={k.status} /></TableCell></TableRow>)}
                  {!a.tickets.length && <EmptyRow colSpan={4} label="No maintenance tickets yet." />}
                </TableBody>
              </Table>
            </CardContent>
          </TabsContent>

          <TabsContent value="calls">
            <ActivityHeader icon={PhoneCall} title="Tenant calls" description="Reminder outcomes, promises and call transcripts" tone="bg-sky-100 text-sky-700 dark:bg-sky-950 dark:text-sky-300" />
            <CardContent className="px-0">
              <Table>
                <TableHeader><TableRow><TableHead>Time</TableHead><TableHead>Tenant</TableHead><TableHead>Call result</TableHead><TableHead>Promise</TableHead><TableHead>Transcript</TableHead><TableHead>Status</TableHead></TableRow></TableHeader>
                <TableBody>
                  {a.calls.map((c) => (
                    <TableRow key={c.id}>
                      <TableCell className="whitespace-nowrap text-muted-foreground">{c.ts}</TableCell>
                      <TableCell><div className="flex items-center gap-3"><PersonAvatar name={c.name} className="size-9" /><div><p className="font-medium">{c.name}</p><p className="text-xs text-muted-foreground">Room {c.room} · {LANG[c.language]}</p></div></div></TableCell>
                      <TableCell className="max-w-60"><p className="font-medium capitalize">{c.outcome?.replace(/_/g, " ") ?? "No outcome yet"}</p>{c.reason && <p className="mt-1 text-xs leading-5 text-muted-foreground">{c.reason}</p>}</TableCell>
                      <TableCell className="whitespace-nowrap">{c.promise_date ?? <span className="text-muted-foreground">—</span>}</TableCell>
                      <TableCell>
                        {c.transcript?.trim() ? <TranscriptDisclosure transcript={c.transcript} /> : cfg && !cfg.twilio && !cfg.voice && !c.outcome ? (
                          <div className="flex min-w-72 gap-2"><Input className="h-9" placeholder="Type the tenant's response…" value={said[c.id] ?? ""} onChange={(e) => setSaid({ ...said, [c.id]: e.target.value })} /><Button size="sm" variant="outline" className="h-9" onClick={() => say(c.id)}>Send</Button></div>
                        ) : <span className="text-sm text-muted-foreground">No transcript</span>}
                      </TableCell>
                      <TableCell><StatusBadge status={c.status} /></TableCell>
                    </TableRow>
                  ))}
                  {!a.calls.length && <EmptyRow colSpan={6} label="No call activity yet." />}
                </TableBody>
              </Table>
              {cfg && !cfg.twilio && !cfg.voice && <div className="mx-4 mt-4 flex gap-3 rounded-xl border border-amber-200 bg-amber-50 p-4 text-sm text-amber-900 dark:border-amber-900 dark:bg-amber-950/40 dark:text-amber-200"><ClipboardList className="mt-0.5 size-4 shrink-0" /><p><span className="font-medium">Mock call mode.</span> Type what the tenant would say to test call outcomes without a phone provider.</p></div>}
            </CardContent>
          </TabsContent>

          <TabsContent value="audit">
            <ActivityHeader icon={ShieldCheck} title="Audit log" description="System actions and who initiated them" tone="bg-slate-100 text-slate-700 dark:bg-slate-900 dark:text-slate-300" />
            <CardContent className="px-0">
              <Table>
                <TableHeader><TableRow><TableHead>Time</TableHead><TableHead>Actor</TableHead><TableHead>Action</TableHead><TableHead>Details</TableHead></TableRow></TableHeader>
                <TableBody>
                  {a.audit.map((x, i) => <TableRow key={i} className="align-top"><TableCell className="whitespace-nowrap text-muted-foreground">{x.ts.slice(0, 19).replace("T", " ")}</TableCell><TableCell><Badge variant="outline" className="font-normal">{x.actor}</Badge></TableCell><TableCell className="font-medium capitalize">{x.action.replace(/_/g, " ")}</TableCell><TableCell><AuditDetails payload={x.payload} /></TableCell></TableRow>)}
                  {!a.audit.length && <EmptyRow colSpan={4} label="No audit events yet." />}
                </TableBody>
              </Table>
            </CardContent>
          </TabsContent>
        </Card>
      </Tabs>
    </>
  )
}
