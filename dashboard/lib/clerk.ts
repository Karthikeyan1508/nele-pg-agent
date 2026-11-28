// Clerk is on only when its publishable key is set. Without it the dashboard runs open, as before, for local mock use.
export const CLERK_ON = !!process.env.NEXT_PUBLIC_CLERK_PUBLISHABLE_KEY
