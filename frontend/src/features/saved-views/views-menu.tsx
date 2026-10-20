import { Bookmark, BookmarkPlus, Pin, PinOff, Save, Trash2, Users } from 'lucide-react'
import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { toast } from 'sonner'

import { Button } from '@/components/ui/button'
import { Checkbox } from '@/components/ui/checkbox'
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from '@/components/ui/dialog'
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuLabel,
  DropdownMenuSeparator,
  DropdownMenuTrigger,
} from '@/components/ui/dropdown-menu'
import { ErrorMessage } from '@/components/ui/error-message'
import { FormField } from '@/components/ui/form-field'
import { Input } from '@/components/ui/input'

import { type SavedView, type ViewState, useSavedViews, useViewMutations } from './api'

/** Saved setups of this table: apply one, save the current one, share or pin it. */
export function ViewsMenu({
  resourceId,
  current,
  activeId,
  onApply,
}: {
  resourceId: string
  current: ViewState
  activeId: string | null
  onApply: (view: SavedView) => void
}) {
  const { t } = useTranslation()
  const { data: views = [] } = useSavedViews(resourceId)
  const { create, update, remove } = useViewMutations(resourceId)
  const [saving, setSaving] = useState(false)
  const [name, setName] = useState('')
  const [shared, setShared] = useState(false)
  const [pinned, setPinned] = useState(false)
  const active = views.find((v) => v.id === activeId) ?? null

  return (
    <>
      <DropdownMenu>
        <DropdownMenuTrigger asChild>
          <Button variant={active ? 'secondary' : 'outline'} size="sm">
            <Bookmark /> {active ? active.name : t('views.button')}
          </Button>
        </DropdownMenuTrigger>
        <DropdownMenuContent align="start" className="w-72">
          {views.length > 0 && <DropdownMenuLabel>{t('views.saved')}</DropdownMenuLabel>}
          {views.map((v) => (
            <DropdownMenuItem key={v.id} onSelect={() => onApply(v)} className="gap-2">
              <span className="min-w-0 flex-1 truncate">{v.name}</span>
              {v.shared && (
                <Users className="text-muted-foreground size-3.5" aria-label={t('views.shared')} />
              )}
              {v.pinned && (
                <Pin className="text-muted-foreground size-3.5" aria-label={t('views.pinned')} />
              )}
            </DropdownMenuItem>
          ))}
          {views.length > 0 && <DropdownMenuSeparator />}
          <DropdownMenuItem
            onSelect={() => {
              setName('')
              setShared(false)
              setPinned(false)
              setSaving(true)
            }}
          >
            <BookmarkPlus /> {t('views.saveNew')}
          </DropdownMenuItem>
          {active && (active.mine || active.shared) && (
            <>
              <DropdownMenuItem
                onSelect={() =>
                  update.mutate(
                    { id: active.id, state: current },
                    { onSuccess: () => toast.success(t('views.updated', { name: active.name })) },
                  )
                }
              >
                <Save /> {t('views.updateActive', { name: active.name })}
              </DropdownMenuItem>
              <DropdownMenuItem
                onSelect={() => update.mutate({ id: active.id, pinned: !active.pinned })}
              >
                {active.pinned ? <PinOff /> : <Pin />}{' '}
                {active.pinned ? t('views.unpin') : t('views.pin')}
              </DropdownMenuItem>
              <DropdownMenuItem
                className="text-destructive"
                onSelect={() =>
                  remove.mutate(active.id, { onSuccess: () => toast.success(t('views.deleted')) })
                }
              >
                <Trash2 /> {t('views.delete', { name: active.name })}
              </DropdownMenuItem>
            </>
          )}
        </DropdownMenuContent>
      </DropdownMenu>

      <Dialog open={saving} onOpenChange={setSaving}>
        <DialogContent className="max-w-md">
          <form
            className="grid gap-4"
            onSubmit={(e) => {
              e.preventDefault()
              create.mutate(
                { name: name.trim(), state: current, shared, pinned },
                {
                  onSuccess: (view) => {
                    toast.success(t('views.created'))
                    setSaving(false)
                    onApply(view)
                  },
                },
              )
            }}
          >
            <DialogHeader>
              <DialogTitle>{t('views.saveNew')}</DialogTitle>
              <DialogDescription>{t('views.saveHint')}</DialogDescription>
            </DialogHeader>
            <ErrorMessage error={create.error ?? update.error ?? remove.error} />
            <FormField label={t('views.name')}>
              <Input
                value={name}
                onChange={(e) => setName(e.target.value)}
                maxLength={120}
                autoFocus
              />
            </FormField>
            <label className="flex items-start gap-2 text-sm">
              <Checkbox checked={shared} onChange={(e) => setShared(e.target.checked)} />
              <span>{t('views.shareWithTeam')}</span>
            </label>
            <label className="flex items-start gap-2 text-sm">
              <Checkbox checked={pinned} onChange={(e) => setPinned(e.target.checked)} />
              <span>{t('views.pinToOverview')}</span>
            </label>
            <DialogFooter>
              <Button type="submit" loading={create.isPending} disabled={!name.trim()}>
                <Save /> {t('views.save')}
              </Button>
            </DialogFooter>
          </form>
        </DialogContent>
      </Dialog>
    </>
  )
}
