// Clickjacking protection on Netlify, mirroring frameHeaders() in vite.config.ts:
// only /embed may be framed (by any site); every other page refuses to be framed.
export default async (request: Request, context: { next: () => Promise<Response> }) => {
  const path = new URL(request.url).pathname
  if (path.startsWith('/api/')) return
  const response = await context.next()
  if (path === '/embed' || path.startsWith('/embed/')) {
    response.headers.set('Content-Security-Policy', 'frame-ancestors *')
  } else if (path !== '/embed.js') {
    response.headers.set('X-Frame-Options', 'DENY')
    response.headers.set('Content-Security-Policy', "frame-ancestors 'none'")
  }
  return response
}
