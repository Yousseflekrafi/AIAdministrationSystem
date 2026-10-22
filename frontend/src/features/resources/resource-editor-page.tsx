import { ArrowLeft, KeyRound, Table2 } from 'lucide-react'
import { useMemo, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { Link, useNavigate, useParams } from 'react-router'
import { toast } from 'sonner'

import { Button } from '@/components/ui/button'
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card'
import { Checkbox } from '@/components/ui/checkbox'
import { ConfirmDialog } from '@/components/ui/confirm-dialog'
import { ErrorMessage } from '@/components/ui/error-message'
import { FormField } from '@/components/ui/form-field'
import { Input, NativeSelect } from '@/components/ui/input'
import { Badge, PageHeader, Skeleton } from '@/components/ui/misc'
import { useConnections, useSchema } from '@/features/connections/api'
import type { ColumnInfo, FieldConfig, Operation, ResourceConfig, TableInfo } from '@/lib/types'
import { OPERATIONS } from '@/lib/types'
import { cn } from '@/lib/utils'

import { useDeleteResource, useResourceConfig, useSaveResource } from './api'

interface ColumnRow extends FieldConfig {
  include: boolean
  label: string
}

const SENSITIVE_HINT = /(e-?mail|phone|mobile|address|ssn|iban|card|birth|passport|tax)/i
const SECRET_HINT = /(password|passwd|secret|token|api_?key|hash)/i

function defaultRow(c: ColumnInfo): ColumnRow {
  const orderable = c.category !== 'json' && c.category !== 'other'
  return {
    column_name: c.name,
    include: !SECRET_HINT.test(c.name),
    label: c.name.replace(/_/g, ' ').replace(/^\w/, (x) => x.toUpperCase()),
    visibility: 'visible',
    access: 'read_only',
    sensitive: SENSITIVE_HINT.test(c.name),
    filterable: orderable,
    sortable: orderable,
    searchable: c.category === 'text' && !SENSITIVE_HINT.test(c.name),
  }
}

function rowsFromConfig(table: TableInfo, config: ResourceConfig): ColumnRow[] {
  const byName = new Map(config.fields.map((f) => [f.column_name, f]))
  return table.columns.map((c) => {
    const f = byName.get(c.name)
    return f ? { ...f, include: true, label: f.label } : { ...defaultRow(c), include: false }
  })
}

function opAvailability(table: TableInfo): Record<Operation, string | null> {
  const singlePk = table.primary_key.length === 1
  const priv = table.privileges
  const check = (allowed: boolean, needsPk: boolean) =>
    !allowed ? 'resources.noPrivilege' : needsPk && !singlePk ? 'resources.requiresPk' : null
  return {
    GET: check(priv.select, false),
    POST: check(priv.insert, true),
    PUT: check(priv.update, true),
    DELETE: check(priv.delete, true),
  }
}

function TablePicker({
  projectId,
  onPick,
}: {
  projectId: string
  onPick: (connectionId: string, table: TableInfo) => void
}) {
  const { t } = useTranslation()
  const { data: connections, isLoading } = useConnections(projectId)
  const [connectionId, setConnectionId] = useState<string>()
  const [query, setQuery] = useState('')
  const activeId = connectionId ?? connections?.[0]?.id
  const schema = useSchema(activeId)
  const tables = (schema.data?.tables ?? []).filter((tb) =>
    `${tb.schema_name}.${tb.name}`.toLowerCase().includes(query.toLowerCase()),
  )
  if (isLoading) return <Skeleton className="h-40" />
  return (
    <Card>
      <CardHeader>
        <CardTitle>{t('resources.table')}</CardTitle>
        <CardDescription>{t('resources.chooseTable')}</CardDescription>
      </CardHeader>
      <CardContent className="grid gap-4">
        {connections?.length ? (
          <>
            <div className="grid gap-3 sm:grid-cols-2">
              <FormField label={t('resources.connection')}>
                <NativeSelect value={activeId} onChange={(e) => setConnectionId(e.target.value)}>
                  {connections.map((c) => (
                    <option key={c.id} value={c.id}>
                      {c.name}
                    </option>
                  ))}
                </NativeSelect>
              </FormField>
              <FormField label={t('common.search')}>
                <Input
                  value={query}
                  onChange={(e) => setQuery(e.target.value)}
                  placeholder={t('resources.searchTables')}
                />
              </FormField>
            </div>
            <ErrorMessage error={schema.error} />
            {schema.isLoading ? (
              <Skeleton className="h-40" />
            ) : (
              <ul className="max-h-[28rem] divide-y overflow-y-auto rounded-lg border">
                {tables.map((tb) => (
                  <li key={`${tb.schema_name}.${tb.name}`}>
                    <button
                      type="button"
                      disabled={!tb.privileges.select}
                      onClick={() => activeId && onPick(activeId, tb)}
                      className="hover:bg-accent/50 flex w-full items-center gap-3 px-4 py-2.5 text-start text-sm disabled:cursor-not-allowed disabled:opacity-50"
                    >
                      <Table2 className="text-muted-foreground size-4 shrink-0" aria-hidden />
                      <span className="flex-1 font-mono" dir="ltr">
                        {tb.schema_name}.{tb.name}
                      </span>
                      {tb.kind !== 'table' && <Badge>{tb.kind}</Badge>}
                      {tb.estimated_rows !== null && (
                        <span className="text-muted-foreground text-xs">
                          {t('resources.rows', { count: tb.estimated_rows })}
                        </span>
                      )}
                      {!tb.privileges.select && (
                        <Badge tone="warning">{t('resources.noRead')}</Badge>
                      )}
                    </button>
                  </li>
                ))}
              </ul>
            )}
          </>
        ) : (
          <p className="text-muted-foreground text-sm">{t('connections.empty')}</p>
        )}
      </CardContent>
    </Card>
  )
}

function Editor({
  projectId,
  connectionId,
  table,
  config,
  onChangeTable,
}: {
  projectId: string
  connectionId: string
  table: TableInfo
  config?: ResourceConfig
  onChangeTable?: () => void
}) {
  const { t } = useTranslation()
  const navigate = useNavigate()
  const save = useSaveResource(projectId)
  const remove = useDeleteResource(projectId)
  const [rows, setRows] = useState<ColumnRow[]>(() =>
    config ? rowsFromConfig(table, config) : table.columns.map(defaultRow),
  )
  const [label, setLabel] = useState(
    config?.label ?? table.name.replace(/_/g, ' ').replace(/^\w/, (x) => x.toUpperCase()),
  )
  const [operations, setOperations] = useState<Operation[]>(config?.allowed_operations ?? ['GET'])
  const [enabled, setEnabled] = useState(config?.enabled ?? true)
  const [sortField, setSortField] = useState(config?.settings.default_sort?.field ?? '')
  const [sortDir, setSortDir] = useState<'asc' | 'desc'>(
    config?.settings.default_sort?.direction ?? 'asc',
  )
  const [pageSize, setPageSize] = useState(config?.settings.page_size ?? 25)
  const [requireApproval, setRequireApproval] = useState(config?.settings.require_approval ?? false)
  const [confirmDelete, setConfirmDelete] = useState(false)
  const availability = useMemo(() => opAvailability(table), [table])
  const columns = useMemo(() => new Map(table.columns.map((c) => [c.name, c])), [table])
  const pk = new Set(table.primary_key)

  const update = (name: string, patch: Partial<ColumnRow>) =>
    setRows((prev) => prev.map((r) => (r.column_name === name ? { ...r, ...patch } : r)))

  const sortable = rows.filter((r) => r.include && r.visibility === 'visible' && r.sortable)

  const submit = () => {
    const fields: FieldConfig[] = rows
      .filter((r) => r.include)
      .map((r) => ({
        column_name: r.column_name,
        label: r.label,
        visibility: r.visibility,
        access: r.access,
        sensitive: r.sensitive,
        filterable: r.filterable,
        sortable: r.sortable,
        searchable: r.searchable,
      }))
    save.mutate(
      {
        id: config?.id,
        body: {
          connection_id: connectionId,
          schema_name: table.schema_name,
          table_name: table.name,
          label,
          allowed_operations: operations,
          enabled,
          fields,
          settings: {
            default_sort:
              sortField && sortable.some((r) => r.column_name === sortField)
                ? { field: sortField, direction: sortDir }
                : null,
            page_size: pageSize,
            require_approval: requireApproval,
          },
        },
      },
      {
        onSuccess: () => {
          toast.success(t('resources.saved'))
          void navigate(`/app/projects/${projectId}`)
        },
      },
    )
  }

  return (
    <div className="grid gap-6">
      <Card>
        <CardHeader className="flex-row items-start justify-between gap-4">
          <div className="space-y-1.5">
            <CardTitle className="font-mono" dir="ltr">
              {table.schema_name}.{table.name}
            </CardTitle>
            <CardDescription>{t('resources.description')}</CardDescription>
          </div>
          {onChangeTable && (
            <Button variant="outline" size="sm" onClick={onChangeTable}>
              {t('resources.changeTable')}
            </Button>
          )}
        </CardHeader>
        <CardContent className="grid gap-5">
          <div className="grid gap-4 sm:grid-cols-2">
            <FormField label={t('resources.label')}>
              <Input value={label} onChange={(e) => setLabel(e.target.value)} />
            </FormField>
            {config && (
              <label className="flex items-center gap-2 self-end pb-2 text-sm">
                <Checkbox checked={enabled} onChange={(e) => setEnabled(e.target.checked)} />
                {t('resources.enabled')}
              </label>
            )}
          </div>
          <fieldset className="grid gap-2">
            <legend className="mb-2 text-sm font-medium">{t('resources.operations')}</legend>
            <div className="flex flex-wrap gap-x-6 gap-y-2">
              {OPERATIONS.map((op) => {
                const reason = availability[op]
                return (
                  <label
                    key={op}
                    className={cn('flex items-center gap-2 text-sm', reason && 'opacity-60')}
                    title={reason ? t(reason) : undefined}
                  >
                    <Checkbox
                      checked={operations.includes(op)}
                      disabled={op === 'GET' || Boolean(reason)}
                      onChange={(e) =>
                        setOperations((prev) =>
                          e.target.checked
                            ? OPERATIONS.filter((o) => o === op || prev.includes(o))
                            : prev.filter((o) => o !== op),
                        )
                      }
                    />
                    {t(`resources.ops.${op}`)}
                    {reason && <span className="text-muted-foreground text-xs">({t(reason)})</span>}
                  </label>
                )
              })}
            </div>
            <p className="text-muted-foreground text-xs">{t('resources.operationsHint')}</p>
          </fieldset>
          <div className="grid gap-4 sm:grid-cols-3">
            <FormField label={t('resources.defaultSort')}>
              <NativeSelect value={sortField} onChange={(e) => setSortField(e.target.value)}>
                <option value="">{t('resources.none')}</option>
                {sortable.map((r) => (
                  <option key={r.column_name} value={r.column_name}>
                    {r.label}
                  </option>
                ))}
              </NativeSelect>
            </FormField>
            <FormField label={t('resources.sortDirection')}>
              <NativeSelect
                value={sortDir}
                disabled={!sortField}
                onChange={(e) => setSortDir(e.target.value as 'asc' | 'desc')}
              >
                <option value="asc">{t('resources.ascending')}</option>
                <option value="desc">{t('resources.descending')}</option>
              </NativeSelect>
            </FormField>
            <FormField label={t('resources.pageSize')}>
              <NativeSelect value={pageSize} onChange={(e) => setPageSize(Number(e.target.value))}>
                {[10, 25, 50, 100].map((n) => (
                  <option key={n} value={n}>
                    {n}
                  </option>
                ))}
              </NativeSelect>
            </FormField>
          </div>
          <label className="mt-4 flex items-start gap-2 text-sm">
            <Checkbox
              checked={requireApproval}
              onChange={(e) => setRequireApproval(e.target.checked)}
            />
            <span>
              <span className="font-medium">{t('resources.requireApproval')}</span>
              <span className="text-muted-foreground block text-xs">
                {t('resources.requireApprovalHint')}
              </span>
            </span>
          </label>
        </CardContent>
      </Card>

      <Card className="overflow-hidden">
        <CardHeader>
          <CardTitle>{t('resources.columns')}</CardTitle>
          <CardDescription>{t('resources.excludedHint')}</CardDescription>
        </CardHeader>
        <CardContent className="overflow-x-auto p-0 pt-4">
          <table className="w-full text-sm">
            <thead className="text-muted-foreground border-y text-xs">
              <tr>
                <th className="px-3 py-2 text-start font-medium">{t('resources.include')}</th>
                <th className="px-3 py-2 text-start font-medium">{t('resources.column')}</th>
                <th className="px-3 py-2 text-start font-medium">{t('resources.label')}</th>
                {(
                  [
                    'visibility',
                    'editable',
                    'sensitive',
                    'filterable',
                    'sortable',
                    'searchable',
                  ] as const
                ).map((h) => (
                  <th
                    key={h}
                    className="px-2 py-2 text-center font-medium"
                    title={h === 'sensitive' ? t('resources.sensitiveHint') : undefined}
                  >
                    {t(`resources.${h}`)}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody className="divide-y">
              {rows.map((r) => {
                const col = columns.get(r.column_name)
                if (!col) return null
                const off = !r.include
                const isPk = pk.has(col.name)
                const orderable = col.category !== 'json' && col.category !== 'other'
                const canEdit =
                  !isPk && !col.is_identity && !col.is_generated && r.visibility === 'visible'
                return (
                  <tr key={r.column_name} className={cn(off && 'bg-muted/40')}>
                    <td className="px-3 py-2">
                      <Checkbox
                        checked={r.include}
                        aria-label={`${t('resources.include')} ${col.name}`}
                        onChange={(e) => update(col.name, { include: e.target.checked })}
                      />
                    </td>
                    <td className="px-3 py-2">
                      <span className="flex items-center gap-1.5 font-mono text-xs" dir="ltr">
                        {isPk && (
                          <KeyRound
                            className="text-warning size-3.5"
                            aria-label={t('resources.primaryKey')}
                          />
                        )}
                        {col.name}
                      </span>
                      <span className="text-muted-foreground text-xs" dir="ltr">
                        {col.data_type}
                        {!col.nullable && ' · not null'}
                      </span>
                    </td>
                    <td className="px-3 py-2">
                      <Input
                        className="h-8 min-w-32"
                        value={r.label}
                        disabled={off}
                        onChange={(e) => update(col.name, { label: e.target.value })}
                      />
                    </td>
                    <td className="px-2 py-2 text-center">
                      <Checkbox
                        checked={r.visibility === 'visible'}
                        disabled={off}
                        onChange={(e) =>
                          update(
                            col.name,
                            e.target.checked
                              ? { visibility: 'visible' }
                              : { visibility: 'hidden', access: 'read_only' },
                          )
                        }
                      />
                    </td>
                    <td className="px-2 py-2 text-center">
                      <Checkbox
                        checked={r.access === 'editable'}
                        disabled={off || !canEdit}
                        onChange={(e) =>
                          update(col.name, { access: e.target.checked ? 'editable' : 'read_only' })
                        }
                      />
                    </td>
                    <td className="px-2 py-2 text-center">
                      <Checkbox
                        checked={r.sensitive}
                        disabled={off}
                        onChange={(e) => update(col.name, { sensitive: e.target.checked })}
                      />
                    </td>
                    <td className="px-2 py-2 text-center">
                      <Checkbox
                        checked={r.filterable}
                        disabled={off}
                        onChange={(e) => update(col.name, { filterable: e.target.checked })}
                      />
                    </td>
                    <td className="px-2 py-2 text-center">
                      <Checkbox
                        checked={r.sortable}
                        disabled={off || !orderable}
                        onChange={(e) => update(col.name, { sortable: e.target.checked })}
                      />
                    </td>
                    <td className="px-2 py-2 text-center">
                      <Checkbox
                        checked={r.searchable}
                        disabled={off || col.category !== 'text'}
                        onChange={(e) => update(col.name, { searchable: e.target.checked })}
                      />
                    </td>
                  </tr>
                )
              })}
            </tbody>
          </table>
        </CardContent>
      </Card>

      <ErrorMessage error={save.error} />
      <div className="flex flex-wrap items-center justify-between gap-3">
        {config ? (
          <Button
            variant="ghost"
            className="text-destructive"
            onClick={() => setConfirmDelete(true)}
          >
            {t('resources.deleteTitle')}
          </Button>
        ) : (
          <span />
        )}
        <Button onClick={submit} loading={save.isPending}>
          {t('common.save')}
        </Button>
      </div>

      {config && (
        <ConfirmDialog
          open={confirmDelete}
          onOpenChange={setConfirmDelete}
          title={t('resources.deleteTitle')}
          description={t('resources.deleteConfirm', { label: config.label })}
          confirmLabel={t('common.remove')}
          loading={remove.isPending}
          error={remove.error}
          onConfirm={() =>
            remove.mutate(config.id, {
              onSuccess: () => {
                toast.success(t('resources.deleted'))
                void navigate(`/app/projects/${projectId}`)
              },
            })
          }
        />
      )}
    </div>
  )
}

/** Create: /app/projects/:projectId/resources/new — Edit: /app/resources/:resourceId/edit */
export function ResourceEditorPage() {
  const { t } = useTranslation()
  const { projectId: routeProjectId, resourceId } = useParams()
  const config = useResourceConfig(resourceId)
  const projectId = routeProjectId ?? config.data?.project_id
  const [picked, setPicked] = useState<{ connectionId: string; table: TableInfo } | null>(null)
  const editSchema = useSchema(config.data?.connection_id, config.data?.schema_name)
  const editTable = editSchema.data?.tables.find((tb) => tb.name === config.data?.table_name)

  const back = projectId && (
    <Button variant="ghost" size="sm" asChild>
      <Link to={`/app/projects/${projectId}`}>
        <ArrowLeft className="rtl:rotate-180" /> {t('resources.backToProject')}
      </Link>
    </Button>
  )

  if (resourceId) {
    const error = config.error ?? editSchema.error
    return (
      <>
        <PageHeader
          title={t('resources.editTitle', { label: config.data?.label ?? '' })}
          actions={back}
        />
        <ErrorMessage error={error} />
        {config.data && editTable && projectId ? (
          <Editor
            projectId={projectId}
            connectionId={config.data.connection_id}
            table={editTable}
            config={config.data}
          />
        ) : (
          !error && <Skeleton className="h-64" />
        )}
      </>
    )
  }

  if (!projectId) return null
  return (
    <>
      <PageHeader title={t('resources.newTitle')} actions={back} />
      {picked ? (
        <Editor
          key={`${picked.connectionId}.${picked.table.schema_name}.${picked.table.name}`}
          projectId={projectId}
          connectionId={picked.connectionId}
          table={picked.table}
          onChangeTable={() => setPicked(null)}
        />
      ) : (
        <TablePicker
          projectId={projectId}
          onPick={(connectionId, table) => setPicked({ connectionId, table })}
        />
      )}
    </>
  )
}
