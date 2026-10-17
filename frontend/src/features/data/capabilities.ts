import { useActiveOrganization } from '@/features/organizations/api'
import { useEmbedStore } from '@/stores/embed-store'

/**
 * What the data screens may offer around the table. The server enforces all of it;
 * this only hides buttons that would be refused. Embedded panels use the embed key's
 * role and have no organization feed.
 */
export function useDataCapabilities(): { canExport: boolean; showActivity: boolean } {
  const { organization } = useActiveOrganization()
  const embedRole = useEmbedStore((s) => s.role)
  const role = embedRole ?? organization?.role
  return {
    canExport: Boolean(role && role !== 'viewer'),
    showActivity: !embedRole,
  }
}
