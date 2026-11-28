"use client"
import { useState } from "react"
import { toast } from "sonner"
import { Banknote, ClipboardList, LogIn, LogOut, Plus } from "lucide-react"
import { PageHeader } from "@/components/page-header"
import { PersonAvatar } from "@/components/person-avatar"
import { StatusBadge } from "@/components/status-badge"
import { Badge } from "@/components/ui/badge"
import { Button } from "@/components/ui/button"
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card"
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog"
import { Input } from "@/components/ui/input"
import { Label } from "@/components/ui/label"
import { Skeleton } from "@/components/ui/skeleton"
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table"
import { inr, post, useApi } from "@/lib/api"

type Emp = {
  id: number; name: string; phone: string; role: string; salary: number; status: string; bank_ok: boolean
  today: { status: string; check_in: string | null; check_out: string | null } | null
  month_counts: Record<string, number>; payable: number
  payroll: { amount: number; payout_id: number; status: string | null } | null
}
type Payroll = { month: string; auto: boolean; mock: boolean; rows: { id: number; name: string; amount: number; absent: number; payout_id: number; status: string | null }[] }
type Day = { day: string; status: string; check_in: string | null; check_out: string | null; note: string | null }

const thisMonth = () => new Date().toISOString().slice(0, 7)
const lastMonth = () => { const d = new Date(); d.setDate(1); d.setMonth(d.getMonth() - 1); return d.toISOString().slice(0, 7) }
const errText = (e: unknown) => String(e).replace("Error: ", "")

function AddEmployee({ onDone }: { onDone: () => void }) {
  const empty = { name: "", phone: "", role: "", salary: "", account_no: "", ifsc: "" }
  const [open, setOpen] = useState(false)
  const [f, setF] = useState(empty)
  const [err, setErr] = useState("")
  async function save() {
    try {
      await post("/employees", { ...f, salary: Number(f.salary), account_no: f.account_no || undefined, ifsc: f.ifsc || undefined })
      toast.success(`${f.name} added`)
      setOpen(false); setErr(""); setF(empty); onDone()
    } catch (e) { setErr(errText(e)) }
  }
  const field = (k: keyof typeof empty, label: string, extra = "") => (
    <div className={`space-y-2 ${extra}`}><Label>{label}</Label><Input value={f[k]} onChange={(e) => setF({ ...f, [k]: e.target.value })} /></div>
  )
  return (
    <>
      <Button className="h-9 rounded-xl" onClick={() => setOpen(true)}><Plus /> Add employee</Button>
      <Dialog open={open} onOpenChange={setOpen}>
        <DialogContent className="sm:max-w-md">
          <DialogHeader>
            <DialogTitle>Add employee</DialogTitle>
            <DialogDescription>Bank details are needed to pay salary. Without them the employee is skipped when payroll runs.</DialogDescription>
          </DialogHeader>
          <div className="grid grid-cols-2 gap-3">
            {field("name", "Name", "col-span-2")}{field("phone", "Phone")}{field("role", "Role")}
            {field("salary", "Monthly salary (₹)", "col-span-2")}{field("account_no", "Bank account")}{field("ifsc", "IFSC")}
          </div>
          {err && <p className="text-sm text-red-600">{err}</p>}
          <DialogFooter><Button onClick={save} disabled={!f.name || !f.phone || !f.salary}>Add employee</Button></DialogFooter>
        </DialogContent>
      </Dialog>
    </>
  )
}

function AttendanceLog({ emp, onClose }: { emp: Emp | null; onClose: () => void }) {
  const { data } = useApi<Day[]>(emp ? `/employees/${emp.id}/attendance` : null)
  return (
    <Dialog open={!!emp} onOpenChange={(o) => !o && onClose()}>
      <DialogContent className="sm:max-w-md">
        <DialogHeader><DialogTitle>{emp?.name} · attendance this month</DialogTitle></DialogHeader>
        <div className="max-h-80 space-y-1 overflow-y-auto text-sm">
          {(data ?? []).map((d) => (
            <div key={d.day} className="flex items-center justify-between rounded-lg border px-3 py-2">
              <span>{d.day}</span>
              <span className="text-muted-foreground">{d.check_in ? `${d.check_in}${d.check_out ? ` – ${d.check_out}` : ""}` : d.note ?? ""}</span>
              <Badge variant="outline" className="rounded-full font-normal capitalize">{d.status}</Badge>
            </div>
          ))}
          {data && !data.length && <p className="py-6 text-center text-muted-foreground">Nothing logged this month. Unmarked days are paid.</p>}
        </div>
      </DialogContent>
    </Dialog>
  )
}

function Pin({ payoutId, onClose, onDone }: { payoutId: number | null; onClose: () => void; onDone: () => void }) {
  const [pin, setPin] = useState("")
  async function go() {
    try {
      const r = await post<{ status: string }>("/payouts/confirm", { payout_id: payoutId, pin })
      toast.success(r.status === "success" ? "Salary paid" : "Salary payment started")
      setPin(""); onClose(); onDone()
    } catch (e) { toast.error(errText(e)) }
  }
  return (
    <Dialog open={payoutId !== null} onOpenChange={(o) => !o && onClose()}>
      <DialogContent className="sm:max-w-xs">
        <DialogHeader><DialogTitle>Confirm salary payment</DialogTitle><DialogDescription>Enter your payout PIN. Money moves only after this.</DialogDescription></DialogHeader>
        <Input type="password" inputMode="numeric" autoFocus value={pin} onChange={(e) => setPin(e.target.value)} onKeyDown={(e) => e.key === "Enter" && pin && go()} />
        <DialogFooter><Button onClick={go} disabled={!pin}>Pay</Button></DialogFooter>
      </DialogContent>
    </Dialog>
  )
}

export default function Employees() {
  const [month, setMonth] = useState(thisMonth())
  const [payMonth, setPayMonth] = useState(lastMonth())
  const [log, setLog] = useState<Emp | null>(null)
  const [pinFor, setPinFor] = useState<number | null>(null)
  const emps = useApi<Emp[]>(`/employees?month=${month}`, 10000)
  const pay = useApi<Payroll>(`/payroll?month=${payMonth}`, 10000)
  const reloadAll = () => { emps.reload(); pay.reload() }

  async function act(label: string, path: string, body?: unknown) {
    try { await post(path, body); toast.success(label); reloadAll() } catch (e) { toast.error(errText(e)) }
  }
  async function runPayroll() {
    try {
      const r = await post<{ prepared: unknown[]; skipped: { name: string; why: string }[] }>("/payroll/run", { month: payMonth })
      toast.success(`${r.prepared.length} salaries ready to confirm`)
      r.skipped.forEach((s) => toast.warning(`${s.name}: ${s.why}`))
      reloadAll()
    } catch (e) { toast.error(errText(e)) }
  }
  const list = emps.data ?? []
  return (
    <>
      <PageHeader title="Employees" description={`${list.filter((e) => e.status === "active").length} active · attendance and monthly salary`}>
        <Input type="month" value={month} max={thisMonth()} onChange={(e) => e.target.value && setMonth(e.target.value)} className="h-9 w-40 rounded-xl" aria-label="Attendance month" />
        <AddEmployee onDone={reloadAll} />
      </PageHeader>

      <Card>
        <CardContent className="px-0">
          <Table>
            <TableHeader><TableRow>
              <TableHead>Employee</TableHead><TableHead>Salary</TableHead><TableHead>Today</TableHead><TableHead>{month}: P / A / ½ / L</TableHead><TableHead>Payable</TableHead><TableHead className="w-64" />
            </TableRow></TableHeader>
            <TableBody>
              {!emps.data && Array.from({ length: 3 }).map((_, i) => <TableRow key={i}><TableCell colSpan={6}><Skeleton className="h-8 w-full" /></TableCell></TableRow>)}
              {list.map((e) => {
                const c = e.month_counts
                return (
                  <TableRow key={e.id} className={e.status !== "active" ? "opacity-50" : ""}>
                    <TableCell>
                      <div className="flex items-center gap-3">
                        <PersonAvatar name={e.name} className="size-9" />
                        <div className="leading-tight"><div className="font-medium">{e.name}</div><div className="text-xs text-muted-foreground">{e.role || "—"} · {e.phone}{!e.bank_ok && " · no bank account"}</div></div>
                      </div>
                    </TableCell>
                    <TableCell>{inr(e.salary)}</TableCell>
                    <TableCell className="text-sm">
                      {e.today ? <span className="capitalize">{e.today.status}{e.today.check_in && ` · in ${e.today.check_in}`}{e.today.check_out && ` · out ${e.today.check_out}`}</span> : <span className="text-muted-foreground">Not marked</span>}
                    </TableCell>
                    <TableCell className="text-sm tabular-nums">{c.present ?? 0} / {c.absent ?? 0} / {c.half ?? 0} / {c.leave ?? 0}</TableCell>
                    <TableCell>{inr(e.payable)}</TableCell>
                    <TableCell>
                      {e.status === "active" && (
                        <div className="flex flex-wrap justify-end gap-2">
                          {!e.today?.check_in && <Button size="sm" variant="outline" className="rounded-lg" onClick={() => act(`${e.name} checked in`, `/employees/${e.id}/check-in`)}><LogIn /> In</Button>}
                          {e.today?.check_in && !e.today.check_out && <Button size="sm" variant="outline" className="rounded-lg" onClick={() => act(`${e.name} checked out`, `/employees/${e.id}/check-out`)}><LogOut /> Out</Button>}
                          {!e.today && <Button size="sm" variant="outline" className="rounded-lg" onClick={() => act(`${e.name} marked absent`, `/employees/${e.id}/attendance`, { status: "absent" })}>Absent</Button>}
                          <Button size="sm" variant="ghost" className="rounded-lg" onClick={() => setLog(e)}><ClipboardList /> Log</Button>
                        </div>
                      )}
                    </TableCell>
                  </TableRow>
                )
              })}
              {emps.data && !list.length && <TableRow><TableCell colSpan={6} className="py-10 text-center text-muted-foreground">No employees yet. Add the first one.</TableCell></TableRow>}
            </TableBody>
          </Table>
        </CardContent>
      </Card>

      <Card>
        <CardHeader className="flex-row flex-wrap items-center justify-between gap-3">
          <CardTitle className="flex items-center gap-2"><Banknote className="size-5" /> Payroll</CardTitle>
          <div className="flex flex-wrap items-center gap-3">
            <Badge variant="outline" className="rounded-full font-normal">{pay.data?.auto ? "Runs by itself on the 1st" : "Automatic run is off (PAYROLL_AUTO)"}</Badge>
            <Badge variant="outline" className="rounded-full font-normal">{pay.data?.mock ? "Simulated payouts" : "Live RazorpayX payouts"}</Badge>
            <Input type="month" value={payMonth} max={thisMonth()} onChange={(e) => e.target.value && setPayMonth(e.target.value)} className="h-9 w-40 rounded-xl" aria-label="Payroll month" />
            <Button className="h-9 rounded-xl" onClick={runPayroll}>Run payroll now</Button>
          </div>
        </CardHeader>
        <CardContent className="px-0">
          <Table>
            <TableHeader><TableRow><TableHead>Employee</TableHead><TableHead>Absent days</TableHead><TableHead>Amount</TableHead><TableHead>Status</TableHead><TableHead className="w-32" /></TableRow></TableHeader>
            <TableBody>
              {(pay.data?.rows ?? []).map((r) => (
                <TableRow key={r.id}>
                  <TableCell className="font-medium">{r.name}</TableCell>
                  <TableCell>{r.absent}</TableCell>
                  <TableCell>{inr(r.amount)}</TableCell>
                  <TableCell><StatusBadge status={r.status ?? "pending_confirm"} /></TableCell>
                  <TableCell>{r.status === "pending_confirm" && <Button size="sm" className="rounded-lg" onClick={() => setPinFor(r.payout_id)}>Confirm with PIN</Button>}</TableCell>
                </TableRow>
              ))}
              {pay.data && !pay.data.rows.length && <TableRow><TableCell colSpan={5} className="py-8 text-center text-muted-foreground">Nothing prepared for {payMonth}. Run payroll to prepare each salary, then confirm each with your PIN.</TableCell></TableRow>}
            </TableBody>
          </Table>
        </CardContent>
      </Card>

      <AttendanceLog emp={log} onClose={() => setLog(null)} />
      <Pin payoutId={pinFor} onClose={() => setPinFor(null)} onDone={reloadAll} />
    </>
  )
}
