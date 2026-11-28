import type { Metadata } from "next"
import { Geist, Geist_Mono } from "next/font/google"
import "./globals.css"
import { ClerkProvider } from "@clerk/nextjs"
import { shadcn } from "@clerk/ui/themes"
import { AppShell } from "@/components/app-shell"
import { Toaster } from "@/components/ui/sonner"
import { CLERK_ON } from "@/lib/clerk"

const geistSans = Geist({ variable: "--font-geist-sans", subsets: ["latin"] })
const geistMono = Geist_Mono({ variable: "--font-geist-mono", subsets: ["latin"] })

export const metadata: Metadata = {
  title: "Nele",
  description: "PG rent dashboard",
}

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en" className={`${geistSans.variable} ${geistMono.variable} h-full antialiased`}>
      <body className="min-h-full">
        {CLERK_ON ? <ClerkProvider appearance={{ theme: shadcn }}><AppShell>{children}</AppShell></ClerkProvider> : <AppShell>{children}</AppShell>}
        <Toaster richColors position="top-right" />
      </body>
    </html>
  )
}
