const MAILPIT = process.env.MAILPIT_URL ?? 'http://localhost:8025'

interface MessageSummary {
  ID: string
  To: { Address: string }[]
  Subject: string
}

/** Polls Mailpit for the newest email to `to` and returns the first `token=` in it. */
export async function latestToken(to: string, subjectContains: string): Promise<string> {
  for (let attempt = 0; attempt < 20; attempt++) {
    const list = (await (await fetch(`${MAILPIT}/api/v1/messages`)).json()) as { messages: MessageSummary[] }
    const message = list.messages.find(
      (m) => m.To.some((r) => r.Address === to) && m.Subject.includes(subjectContains),
    )
    if (message) {
      const full = (await (await fetch(`${MAILPIT}/api/v1/message/${message.ID}`)).json()) as { Text: string }
      const match = /token=([\w-]+)/.exec(full.Text)
      if (match?.[1]) return match[1]
    }
    await new Promise((r) => setTimeout(r, 250))
  }
  throw new Error(`No "${subjectContains}" email for ${to}`)
}
