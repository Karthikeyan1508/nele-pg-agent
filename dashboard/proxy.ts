import { NextResponse } from "next/server"
import { clerkMiddleware } from "@clerk/nextjs/server"

const clerkOn = !!process.env.NEXT_PUBLIC_CLERK_PUBLISHABLE_KEY && !!process.env.CLERK_SECRET_KEY

// Every route, including the /api proxy to the backend, needs a signed-in user except the sign-in and sign-up pages.
export default clerkOn
  ? clerkMiddleware(async (auth, req) => {
      const { pathname } = req.nextUrl
      if (!pathname.startsWith("/sign-in") && !pathname.startsWith("/sign-up")) await auth.protect()
    })
  : () => NextResponse.next()

export const config = {
  matcher: [
    "/((?!_next|[^?]*\.(?:html?|css|js(?!on)|jpe?g|webp|png|gif|svg|ttf|woff2?|ico|csv|docx?|xlsx?|zip|webmanifest)).*)",
    "/(api|trpc)(.*)",
    "/__clerk/(.*)",
  ],
}
