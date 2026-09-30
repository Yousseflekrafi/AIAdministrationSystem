import { zodResolver } from '@hookform/resolvers/zod'
import { useForm } from 'react-hook-form'
import { useTranslation } from 'react-i18next'
import { z } from 'zod'

import { Button } from '@/components/ui/button'
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from '@/components/ui/dialog'
import { ErrorMessage } from '@/components/ui/error-message'
import { FormField } from '@/components/ui/form-field'
import { Input } from '@/components/ui/input'

import { useCreateOrganization } from './api'

export function CreateOrganizationForm({ onCreated }: { onCreated?: () => void }) {
  const { t } = useTranslation()
  const create = useCreateOrganization()
  const schema = z.object({ name: z.string().trim().min(1, t('auth.required')).max(120) })
  const form = useForm<z.infer<typeof schema>>({
    resolver: zodResolver(schema),
    defaultValues: { name: '' },
  })
  return (
    <form
      onSubmit={form.handleSubmit((values) =>
        create.mutate(values, { onSuccess: () => onCreated?.() }),
      )}
      className="grid gap-4"
      noValidate
    >
      <ErrorMessage error={create.error} />
      <FormField label={t('orgs.name')} error={form.formState.errors.name?.message}>
        <Input autoFocus placeholder="Acme" {...form.register('name')} />
      </FormField>
      <Button type="submit" loading={create.isPending}>
        {t('orgs.create')}
      </Button>
    </form>
  )
}

export function CreateOrganizationDialog({
  open,
  onOpenChange,
}: {
  open: boolean
  onOpenChange: (open: boolean) => void
}) {
  const { t } = useTranslation()
  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>{t('orgs.create')}</DialogTitle>
          <DialogDescription>{t('orgs.createFirstDescription')}</DialogDescription>
        </DialogHeader>
        <CreateOrganizationForm onCreated={() => onOpenChange(false)} />
        <DialogFooter />
      </DialogContent>
    </Dialog>
  )
}
