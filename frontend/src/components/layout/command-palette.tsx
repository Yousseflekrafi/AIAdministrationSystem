import * as DialogPrimitive from '@radix-ui/react-dialog'
import { Command } from 'cmdk'
import { FolderKanban, Monitor, Moon, Plus, Sparkles, Sun } from 'lucide-react'
import { type ReactNode, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { useNavigate } from 'react-router'

import { useActiveOrganization } from '@/features/organizations/api'
import { useProjects } from '@/features/projects/api'
import { useUiStore } from '@/stores/ui-store'

import { NAV_SECTIONS } from './nav-items'

function Item({
  onSelect,
  children,
  disabled,
  value,
}: {
  onSelect?: () => void
  children: ReactNode
  disabled?: boolean
  value?: string
}) {
  return (
    <Command.Item
      value={value}
      onSelect={onSelect}
      disabled={disabled}
      className="aria-selected:bg-accent aria-selected:text-accent-foreground flex cursor-default items-center gap-2.5 rounded-md px-2.5 py-2 text-sm select-none data-[disabled=true]:opacity-60 [&_svg]:size-4 [&_svg]:shrink-0"
    >
      {children}
    </Command.Item>
  )
}

const groupClass =
  '[&_[cmdk-group-heading]]:text-muted-foreground px-2 py-1.5 [&_[cmdk-group-heading]]:px-2.5 [&_[cmdk-group-heading]]:pb-1 [&_[cmdk-group-heading]]:text-xs [&_[cmdk-group-heading]]:font-medium'

export function CommandPalette({ onCreateProject }: { onCreateProject: () => void }) {
  const { t } = useTranslation()
  const navigate = useNavigate()
  const open = useUiStore((s) => s.commandPaletteOpen)
  const setOpen = useUiStore((s) => s.setCommandPaletteOpen)
  const setTheme = useUiStore((s) => s.setTheme)
  const { organization } = useActiveOrganization()
  const { data: projects = [] } = useProjects(organization?.id)
  const [query, setQuery] = useState('')
  const permissions = organization?.permissions ?? []

  const run = (action: () => void) => {
    setOpen(false)
    setQuery('')
    action()
  }

  return (
    <DialogPrimitive.Root open={open} onOpenChange={setOpen}>
      <DialogPrimitive.Portal>
        <DialogPrimitive.Overlay className="fixed inset-0 z-50 bg-black/40 backdrop-blur-[2px]" />
        <DialogPrimitive.Content
          className="bg-popover text-popover-foreground fixed start-1/2 top-[15vh] z-50 w-[calc(100%-2rem)] max-w-xl overflow-hidden rounded-xl border shadow-2xl ltr:-translate-x-1/2 rtl:translate-x-1/2"
          aria-describedby={undefined}
        >
          <DialogPrimitive.Title className="sr-only">{t('palette.open')}</DialogPrimitive.Title>
          <Command loop>
            <Command.Input
              value={query}
              onValueChange={setQuery}
              placeholder={t('palette.placeholder')}
              className="placeholder:text-muted-foreground h-12 w-full border-b bg-transparent px-4 text-sm outline-none"
            />
            <Command.List className="max-h-[min(60vh,400px)] overflow-y-auto py-1">
              {/* With a query, the "Ask" entry is always shown, so "no results" would be misleading. */}
              {!query.trim() && (
                <Command.Empty className="text-muted-foreground py-8 text-center text-sm">
                  {t('common.noResults')}
                </Command.Empty>
              )}

              {query.trim() && (
                <Command.Group heading={t('nav.ask')} className={groupClass} forceMount>
                  {/* Natural-language execution is not wired yet; say so instead of pretending. */}
                  <Item value={`ask ${query}`} disabled>
                    <Sparkles />
                    <span className="flex-1 truncate">
                      {t('palette.ask', { query: query.trim() })}
                    </span>
                    <span className="text-muted-foreground text-xs">
                      {t('palette.askUnavailable')}
                    </span>
                  </Item>
                </Command.Group>
              )}

              <Command.Group heading={t('palette.navigation')} className={groupClass}>
                {NAV_SECTIONS.flatMap((s) => s.items)
                  .filter((item) => !item.plannedPhase)
                  .filter((item) => !item.permission || permissions.includes(item.permission))
                  .map((item) => (
                    <Item
                      key={item.to}
                      value={t(item.labelKey)}
                      onSelect={() => run(() => void navigate(item.to))}
                    >
                      <item.icon /> {t(item.labelKey)}
                    </Item>
                  ))}
              </Command.Group>

              {projects.length > 0 && (
                <Command.Group heading={t('palette.projects')} className={groupClass}>
                  {projects.map((project) => (
                    <Item
                      key={project.id}
                      value={`project ${project.name}`}
                      onSelect={() => run(() => void navigate(`/app/projects/${project.id}`))}
                    >
                      <FolderKanban /> {project.name}
                    </Item>
                  ))}
                </Command.Group>
              )}

              <Command.Group heading={t('palette.actions')} className={groupClass}>
                {permissions.includes('project.create') && (
                  <Item value={t('palette.newProject')} onSelect={() => run(onCreateProject)}>
                    <Plus /> {t('palette.newProject')}
                  </Item>
                )}
              </Command.Group>

              <Command.Group heading={t('palette.preferences')} className={groupClass}>
                <Item
                  value={`${t('theme.label')} ${t('theme.light')}`}
                  onSelect={() => run(() => setTheme('light'))}
                >
                  <Sun /> {t('theme.label')}: {t('theme.light')}
                </Item>
                <Item
                  value={`${t('theme.label')} ${t('theme.dark')}`}
                  onSelect={() => run(() => setTheme('dark'))}
                >
                  <Moon /> {t('theme.label')}: {t('theme.dark')}
                </Item>
                <Item
                  value={`${t('theme.label')} ${t('theme.system')}`}
                  onSelect={() => run(() => setTheme('system'))}
                >
                  <Monitor /> {t('theme.label')}: {t('theme.system')}
                </Item>
              </Command.Group>
            </Command.List>
          </Command>
        </DialogPrimitive.Content>
      </DialogPrimitive.Portal>
    </DialogPrimitive.Root>
  )
}
