/** True on AAP's /embed page (rendered inside a customer's iframe). */
export function isEmbedPage(): boolean {
  const path = window.location.pathname
  return path === '/embed' || path.startsWith('/embed/')
}
