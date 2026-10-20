/**
 * When the person last really used the app (pointer, keyboard, scroll, touch), shared by
 * every open tab. Background polling never counts. The value is sent to the server on
 * token refresh, which ends sessions idle longer than the limit.
 */
const KEY = 'aap-last-activity'
const EVENTS = ['pointerdown', 'pointermove', 'keydown', 'wheel', 'touchstart', 'scroll'] as const
const WRITE_EVERY_MS = 5_000

// 0 = no activity seen in this page yet (loading a page is not use by itself).
let memory = 0
let started = false

function read(): number {
  try {
    const stored = Number(localStorage.getItem(KEY))
    return Number.isFinite(stored) && stored > memory ? stored : memory
  } catch {
    return memory
  }
}

/** Record activity now (also used by "Stay signed in"). */
export function markActive(): void {
  memory = Date.now()
  try {
    localStorage.setItem(KEY, String(memory))
  } catch {
    // Storage blocked: this tab still tracks its own activity in memory.
  }
}

/** Seconds since the last real use, or null when unknown (the server then decides). */
export function idleSeconds(): number | null {
  const last = read()
  return last ? Math.max(0, Math.floor((Date.now() - last) / 1000)) : null
}

/**
 * Start listening once per signed-in page (opening the app counts as use). Cheap: at
 * most one storage write every 5 seconds.
 */
export function startActivityTracking(): void {
  if (started || typeof window === 'undefined') return
  started = true
  markActive()
  let lastWrite = 0
  const onActivity = () => {
    const now = Date.now()
    memory = now
    if (now - lastWrite > WRITE_EVERY_MS) {
      lastWrite = now
      markActive()
    }
  }
  for (const event of EVENTS) {
    window.addEventListener(event, onActivity, { passive: true, capture: true })
  }
}
