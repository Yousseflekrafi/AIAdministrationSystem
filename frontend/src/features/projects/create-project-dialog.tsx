import { zodResolver } from '@hookform/resolvers/zod'
import { useForm } from 'react-hook-form'
import { useTranslation } from 'react-i18next'
import { useNavigate } from 'react-router'
import { toast } from 'sonner'
import { z } from 'zod'

import { Button } from '@/components/ui/button'
import {
  Dialog,
  DialogContent,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from '@/components/ui/dialog'
import { ErrorMessage } from '@/components/ui/error-message'
import { FormField } from '@/components/ui/form-field'
import { Input, Textarea } from '@/components/ui/input'

import { useCreateProject } from './api'

export function CreateProjectDialog({
  organizationId,
  open,
  onOpenChange,
}: {
  organizationId: string
  open: boolean
  onOpenChange: (open: boolean) => void
}) {
  const { t } = useTranslation()
  const navigate = useNavigate()
  const create = useCreateProject()
  const schema = z.object({
    name: z.string().trim().min(1, t('auth.required')).max(120),
    description: z.string().trim().max(2000),
  })
  const form = useForm<z.infer<typeof schema>>({
    resolver: zodResolver(schema),
    defaultValues: { name: '', description: '' },
  })

  const onSubmit = form.handleSubmit(({ name, description }) =>
    create.mutate(
      { organization_id: organizationId, name, ...(description ? { description } : {}) },
      {
        onSuccess: (project) => {
          toast.success(t('projects.created'))
          form.reset()
          onOpenChange(false)
          void navigate(`/app/projects/${project.id}`)
        },
      },
    ),
  )

  return (
    <Dialog
      open={open}
      onOpenChange={(next) => {
        if (!next) create.reset()
        onOpenChange(next)
      }}
    >
      <DialogContent>
        <DialogHeader>
          <DialogTitle>{t('projects.new')}</DialogTitle>
        </DialogHeader>
        <form onSubmit={onSubmit} className="grid gap-4" noValidate>
          <ErrorMessage error={create.error} />
          <FormField label={t('projects.name')} error={form.formState.errors.name?.message}>
            <Input autoFocus placeholder="Back office" {...form.register('name')} />
          </FormField>
          <FormField
            label={`${t('projects.descriptionLabel')} (${t('common.optional')})`}
            error={form.formState.errors.description?.message}
          >
            <Textarea rows={3} {...form.register('description')} />
          </FormField>
          <DialogFooter>
            <Button type="button" variant="outline" onClick={() => onOpenChange(false)}>
              {t('common.cancel')}
            </Button>
            <Button type="submit" loading={create.isPending}>
              {t('common.create')}
            </Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  )
}
