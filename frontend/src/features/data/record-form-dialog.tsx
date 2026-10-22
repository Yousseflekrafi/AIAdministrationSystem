import { useEffect } from 'react'
import { useForm } from 'react-hook-form'
import { useTranslation } from 'react-i18next'
import { toast } from 'sonner'

import { Button } from '@/components/ui/button'
import { Checkbox } from '@/components/ui/checkbox'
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
import type { CellValue, FieldView, RecordItem } from '@/lib/types'

import { isSubmitted } from '@/features/approvals/api'

import { useSaveRecord } from './api'

type FormValues = Record<string, string | boolean>

function toFormValue(field: FieldView, value: CellValue | undefined): string | boolean {
  if (field.category === 'boolean') return value === true
  if (value === null || value === undefined) return ''
  if (field.category === 'json') return JSON.stringify(value, null, 2)
  if (field.category === 'datetime' && typeof value === 'string') return value.slice(0, 16)
  return typeof value === 'object' ? JSON.stringify(value) : String(value)
}

function fromFormValue(field: FieldView, value: string | boolean): CellValue {
  if (field.category === 'boolean') return Boolean(value)
  const text = String(value)
  if (text === '' && field.nullable) return null
  if (field.category === 'json') return JSON.parse(text) as CellValue
  if (field.category === 'datetime' && text) return new Date(text).toISOString()
  return text
}

/** Generated from the resource's editable fields; the backend validates everything again. */
export function RecordFormDialog({
  resourceId,
  fields,
  record,
  open,
  onOpenChange,
  proposed,
}: {
  resourceId: string
  fields: FieldView[]
  record: RecordItem | null
  open: boolean
  onOpenChange: (open: boolean) => void
  /** Values suggested by the AI: pre-filled and marked as changed, never saved without the user. */
  proposed?: Record<string, CellValue> | null
}) {
  const { t } = useTranslation()
  const save = useSaveRecord(resourceId)
  const editable = fields.filter((f) => f.editable)
  const initial = (): FormValues =>
    Object.fromEntries(editable.map((f) => [f.name, toFormValue(f, record?.values[f.name])]))
  const form = useForm<FormValues>({ defaultValues: initial() })

  useEffect(() => {
    if (open) {
      form.reset(initial())
      save.reset()
      for (const f of editable) {
        if (proposed && f.name in proposed) {
          form.setValue(f.name, toFormValue(f, proposed[f.name]), { shouldDirty: true })
        }
      }
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [open, record?.id, proposed])

  const onSubmit = form.handleSubmit((values) => {
    const out: Record<string, CellValue> = {}
    try {
      for (const f of editable) {
        // On edit, only send fields the user changed.
        if (record && !form.formState.dirtyFields[f.name]) continue
        out[f.name] = fromFormValue(f, values[f.name] ?? '')
      }
    } catch {
      form.setError('root', { message: t('common.genericError') })
      return
    }
    if (record && Object.keys(out).length === 0) {
      onOpenChange(false)
      return
    }
    save.mutate(
      { id: record?.id, values: out },
      {
        onSuccess: (result) => {
          if (isSubmitted(result)) toast.info(t('approvals.submitted'))
          else toast.success(record ? t('data.saved') : t('data.created'))
          onOpenChange(false)
        },
      },
    )
  })

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="max-h-[90vh] overflow-y-auto">
        <DialogHeader>
          <DialogTitle>{record ? t('data.edit') : t('data.add')}</DialogTitle>
        </DialogHeader>
        {proposed && (
          <p className="bg-accent/60 text-accent-foreground rounded-md px-3 py-2 text-xs">
            {t('ai.reviewHint')}
          </p>
        )}
        <form onSubmit={onSubmit} className="grid gap-4" noValidate>
          <ErrorMessage error={save.error} />
          {form.formState.errors.root && (
            <p className="text-destructive text-sm">{form.formState.errors.root.message}</p>
          )}
          {editable.map((f) => {
            const required = !f.nullable && !record
            const error = form.formState.errors[f.name] ? t('auth.required') : undefined
            if (f.category === 'boolean') {
              return (
                <label key={f.name} className="flex items-center gap-2 text-sm font-medium">
                  <Checkbox {...form.register(f.name)} />
                  {f.label}
                </label>
              )
            }
            const type =
              f.category === 'integer'
                ? 'number'
                : f.category === 'decimal' || f.category === 'float'
                  ? 'text'
                  : f.category === 'date'
                    ? 'date'
                    : f.category === 'datetime'
                      ? 'datetime-local'
                      : 'text'
            return (
              <FormField
                key={f.name}
                label={f.nullable ? `${f.label} (${t('common.optional')})` : f.label}
                error={error}
              >
                {f.category === 'json' ? (
                  <Textarea
                    rows={4}
                    className="font-mono text-xs"
                    {...form.register(f.name, { required })}
                  />
                ) : (
                  <Input
                    type={type}
                    inputMode={type === 'text' && f.category !== 'text' ? 'decimal' : undefined}
                    {...form.register(f.name, { required })}
                  />
                )}
              </FormField>
            )
          })}
          <DialogFooter>
            <Button type="button" variant="outline" onClick={() => onOpenChange(false)}>
              {t('common.cancel')}
            </Button>
            <Button type="submit" loading={save.isPending}>
              {t('common.save')}
            </Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  )
}
