"use client"

import { MessageSquareText } from "lucide-react"

import { Button } from "@/components/ui/button"
import { Dialog, DialogContent, DialogDescription, DialogHeader, DialogTitle, DialogTrigger } from "@/components/ui/dialog"
import { cn } from "@/lib/utils"

export function TranscriptDisclosure({ transcript, className }: { transcript: string | null; className?: string }) {
  const text = transcript?.trim()

  if (!text) return <span className="text-sm text-muted-foreground">No transcript</span>

  const wordCount = text.split(/\s+/).length

  return (
    <Dialog>
      <DialogTrigger render={<Button variant="outline" className={cn("h-9 min-w-52 justify-start", className)} />}>
        <MessageSquareText className="text-primary" />
        <span>View transcript</span>
        <span className="ml-auto text-xs font-normal text-muted-foreground">{wordCount} words</span>
      </DialogTrigger>
      <DialogContent className="overflow-hidden p-0 sm:max-w-2xl">
        <DialogHeader className="border-b px-5 py-4">
          <DialogTitle className="flex items-center gap-2"><MessageSquareText className="size-4 text-primary" /> Call transcript</DialogTitle>
          <DialogDescription>{wordCount} words from this conversation</DialogDescription>
        </DialogHeader>
        <div className="max-h-[65vh] overflow-y-auto whitespace-pre-wrap px-5 pb-6 text-sm leading-7 text-foreground/80">
          {text}
        </div>
      </DialogContent>
    </Dialog>
  )
}
