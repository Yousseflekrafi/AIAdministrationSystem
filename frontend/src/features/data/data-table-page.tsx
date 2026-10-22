import {
  type ColumnDef,
  flexRender,
  getCoreRowModel,
  type RowSelectionState,
  useReactTable,
  type VisibilityState,
} from '@tanstack/react-table'
import {
  ArrowDown,
  ArrowUp,
  ArrowUpDown,
  BarChart3,
  BellRing,
  CalendarClock,
  Columns3,
  Download,
  Filter,
  Pencil,
  Plus,
  Search,
  Sparkles,
  Trash2,
} from 'lucide-react'
import { useEffect, useMemo, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { useParams, useSearchParams } from 'react-router'
import { toast } from 'sonner'

import { Button } from '@/components/ui/button'
import { Card } from '@/components/ui/card'
import { Checkbox } from '@/components/ui/checkbox'
import { ConfirmDialog } from '@/components/ui/confirm-dialog'
import { AccessLabel } from '@/components/ui/access-label'
import {
  DropdownMenu,
  DropdownMenuCheckboxItem,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuTrigger,
} from '@/components/ui/dropdown-menu'
import { ErrorMessage } from '@/components/ui/error-message'
import { Input } from '@/components/ui/input'
import { Badge, EmptyState, PageHeader, Skeleton } from '@/components/ui/misc'
import { type SavedView, useSavedViews } from '@/features/saved-views/api'
import { ViewsMenu } from '@/features/saved-views/views-menu'
import { AlertsDialog } from '@/features/data-alerts/alerts-dialog'
import { ReportsDialog } from '@/features/scheduled-reports/reports-dialog'
import { isSubmitted } from '@/features/approvals/api'
import { ActivityFeed } from '@/features/activity/activity-feed'
import { type AskReview, AskPanel } from '@/features/ai/ask-panel'
import { useResourceView } from '@/features/resources/api'
import type { CellValue, FieldView, QueryFilter, RecordItem, ResourceView } from '@/lib/types'
import { cn } from '@/lib/utils'

import { type RecordQueryState, useBulkDelete, useDeleteRecord, useRecords } from './api'
import { Cell } from './cell'
import { FilterPanel } from './filter-panel'
import { chartableFields } from './chartable'
import { ResourceInsights } from './insights'
import { useExportRecords } from './overview-api'
import { RecordFormDialog } from './record-form-dialog'
import { useDataCapabilities } from './capabilities'

function useDebounced<T>(value: T, ms: number): T {
  const [debounced, setDebounced] = useState(value)
  useEffect(() => {
    const id = setTimeout(() => setDebounced(value), ms)
    return () => clearTimeout(id)
  }, [value, ms])
  return debounced
}

function SortIcon({ direction }: { direction: 'asc' | 'desc' | null }) {
  if (direction === 'asc') return <ArrowUp className="size-3.5" />
  if (direction === 'desc') return <ArrowDown className="size-3.5" />
  return <ArrowUpDown className="size-3.5 opacity-40" />
}

function filtersFromUrl(raw: string | null): QueryFilter[] {
  if (!raw) return []
  try {
    const parsed: unknown = JSON.parse(raw)
    return Array.isArray(parsed)
      ? (parsed as Partial<QueryFilter>[]).filter(
          (f): f is QueryFilter => typeof f.field === 'string' && Boolean(f.operator),
        )
      : []
  } catch {
    return []
  }
}

export function DataTable({ resource }: { resource: ResourceView }) {
  const { t } = useTranslation()
  const [params, setParams] = useSearchParams()
  const { canExport, showActivity } = useDataCapabilities()
  const [asking, setAsking] = useState(() => params.get('ask') === '1')
  const [proposed, setProposed] = useState<Record<string, CellValue> | null>(null)
  const exporter = useExportRecords(resource.id)
  const [query, setQuery] = useState<RecordQueryState>(() => ({
    page: 1,
    pageSize: resource.settings.page_size,
    sort: null,
    search: '',
    // Deep link from a chart drill-down: ?filters=[{field, operator, value}].
    filters: filtersFromUrl(params.get('filters')),
  }))
  const [searchInput, setSearchInput] = useState('')
  const search = useDebounced(searchInput, 300)
  const [showFilters, setShowFilters] = useState(() => params.has('filters'))
  const [showInsights, setShowInsights] = useState(true)
  const [visibility, setVisibility] = useState<VisibilityState>({})
  const [selection, setSelection] = useState<RowSelectionState>({})
  const [editing, setEditing] = useState<RecordItem | null>(null)
  const [formOpen, setFormOpen] = useState(false)
  const [deleting, setDeleting] = useState<RecordItem | null>(null)
  const [bulkOpen, setBulkOpen] = useState(false)
  const [alertsOpen, setAlertsOpen] = useState(false)
  const [reportsOpen, setReportsOpen] = useState(false)
  const [activeViewId, setActiveViewId] = useState<string | null>(() => params.get('view'))
  const savedViews = useSavedViews(resource.id, showActivity && Boolean(params.get('view')))
  const applyView = (view: SavedView) => {
    setQuery((q) => ({
      ...q,
      filters: view.state.filters,
      sort: view.state.sort,
      search: view.state.search,
      page: 1,
    }))
    setSearchInput(view.state.search)
    setVisibility(Object.fromEntries(view.state.hidden_columns.map((c) => [c, false])))
    setActiveViewId(view.id)
    if (view.state.filters.length) setShowFilters(true)
  }
  // Deep link from the Overview: ?view=<id> applies that saved view once.
  const [viewFromUrl, setViewFromUrl] = useState(() => params.get('view'))
  if (viewFromUrl && savedViews.data) {
    const view = savedViews.data.find((v) => v.id === viewFromUrl)
    setViewFromUrl(null)
    if (view) applyView(view)
  }

  useEffect(() => {
    setQuery((q) => ({ ...q, search, page: 1 }))
  }, [search])

  // Deep links from cards: ?new=1 opens the create form, ?ask=1 the AI panel (once).
  useEffect(() => {
    if (params.get('new') === '1' && resource.operations.includes('POST')) {
      setEditing(null)
      setFormOpen(true)
    }
    if (params.has('new') || params.has('ask')) {
      const next = new URLSearchParams(params)
      next.delete('new')
      next.delete('ask')
      setParams(next, { replace: true })
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [])

  const review = ({ record, values }: AskReview) => {
    setEditing(record)
    setProposed(values)
    setFormOpen(true)
  }

  const runExport = (format: 'csv' | 'xlsx') =>
    exporter.mutate(
      {
        format,
        search: query.search || undefined,
        filters: query.filters,
        sort: query.sort ? [query.sort] : [],
      },
      {
        onSuccess: () => toast.success(t('data.exported')),
        onError: () => toast.error(t('browser.exportFailed')),
      },
    )

  const { data, isLoading, isFetching, error } = useRecords(resource.id, query)
  const remove = useDeleteRecord(resource.id)
  const bulk = useBulkDelete(resource.id)

  const can = (op: string) => resource.operations.includes(op as never)
  const canEdit = can('PUT') && resource.fields.some((f) => f.editable)
  const canDelete = can('DELETE')
  const searchable = resource.fields.some((f) => f.searchable)
  const filterable = resource.fields.some((f) => f.filterable)

  const toggleSort = (field: FieldView) => {
    if (!field.sortable) return
    setQuery((q) => {
      const current = q.sort?.field === field.name ? q.sort.direction : null
      const next = current === null ? 'asc' : current === 'asc' ? 'desc' : null
      return { ...q, page: 1, sort: next ? { field: field.name, direction: next } : null }
    })
  }

  const columns = useMemo<ColumnDef<RecordItem>[]>(() => {
    const cols: ColumnDef<RecordItem>[] = []
    if (canDelete) {
      cols.push({
        id: '__select',
        enableHiding: false,
        header: ({ table }) => (
          <Checkbox
            aria-label="Select all"
            checked={table.getIsAllPageRowsSelected()}
            onChange={(e) => table.toggleAllPageRowsSelected(e.target.checked)}
          />
        ),
        cell: ({ row }) => (
          <Checkbox
            aria-label="Select row"
            checked={row.getIsSelected()}
            onChange={(e) => row.toggleSelected(e.target.checked)}
          />
        ),
      })
    }
    for (const field of resource.fields) {
      cols.push({
        id: field.name,
        header: field.label,
        accessorFn: (r) => r.values[field.name],
        cell: ({ row }) => <Cell field={field} value={row.original.values[field.name] ?? null} />,
        meta: field,
      })
    }
    if (canEdit || canDelete) {
      cols.push({
        id: '__actions',
        enableHiding: false,
        header: () => <span className="sr-only">{t('data.actions')}</span>,
        cell: ({ row }) => (
          <div className="flex justify-end gap-1">
            {canEdit && (
              <Button
                variant="ghost"
                size="icon"
                className="size-8"
                aria-label={t('data.edit')}
                onClick={() => {
                  setEditing(row.original)
                  setFormOpen(true)
                }}
              >
                <Pencil />
              </Button>
            )}
            {canDelete && (
              <Button
                variant="ghost"
                size="icon"
                className="size-8"
                aria-label={t('data.delete')}
                onClick={() => setDeleting(row.original)}
              >
                <Trash2 />
              </Button>
            )}
          </div>
        ),
      })
    }
    return cols
  }, [resource, canDelete, canEdit, t])

  // TanStack Table v8 is not React-Compiler compatible; the compiler skips this component.
  // eslint-disable-next-line react-hooks/incompatible-library
  const table = useReactTable({
    data: data?.items ?? [],
    columns,
    getCoreRowModel: getCoreRowModel(),
    manualPagination: true,
    manualSorting: true,
    manualFiltering: true,
    getRowId: (row, index) => row.id ?? String(index),
    enableRowSelection: canDelete,
    state: { columnVisibility: visibility, rowSelection: selection },
    onColumnVisibilityChange: setVisibility,
    onRowSelectionChange: setSelection,
  })

  const selectedIds = Object.keys(selection).filter((k) => selection[k])
  const pages = data ? Math.max(1, Math.ceil(data.total / data.page_size)) : 1

  const setFilters = (filters: QueryFilter[]) => {
    setQuery((q) => ({ ...q, filters, page: 1 }))
    setSelection({})
  }

  return (
    <>
      <div className="mb-3 flex flex-wrap items-center gap-2">
        {searchable && (
          <div className="relative w-full max-w-xs">
            <Search
              className="text-muted-foreground absolute start-2.5 top-2.5 size-4"
              aria-hidden
            />
            <Input
              className="ps-8"
              placeholder={t('data.search')}
              value={searchInput}
              onChange={(e) => setSearchInput(e.target.value)}
            />
          </div>
        )}
        {filterable && (
          <Button
            variant={showFilters || query.filters.length ? 'secondary' : 'outline'}
            size="sm"
            onClick={() => setShowFilters((s) => !s)}
          >
            <Filter /> {t('data.filters')}
            {query.filters.length > 0 && <Badge tone="primary">{query.filters.length}</Badge>}
          </Button>
        )}
        {chartableFields(resource).length > 0 && (
          <Button
            variant={showInsights ? 'secondary' : 'outline'}
            size="sm"
            onClick={() => setShowInsights((s) => !s)}
          >
            <BarChart3 /> {showInsights ? t('charts.hideChart') : t('charts.showInsights')}
          </Button>
        )}
        <Button
          variant={asking ? 'secondary' : 'outline'}
          size="sm"
          onClick={() => setAsking((v) => !v)}
        >
          <Sparkles /> {t('browser.askAI')}
        </Button>
        {showActivity && (
          <ViewsMenu
            resourceId={resource.id}
            activeId={activeViewId}
            onApply={applyView}
            current={{
              filters: query.filters,
              sort: query.sort,
              search: searchInput,
              hidden_columns: Object.entries(visibility)
                .filter(([, visible]) => !visible)
                .map(([column]) => column),
            }}
          />
        )}
        {showActivity && (
          <Button variant="outline" size="sm" onClick={() => setAlertsOpen(true)}>
            <BellRing /> {t('dataAlerts.button')}
          </Button>
        )}
        {showActivity && canExport && (
          <Button variant="outline" size="sm" onClick={() => setReportsOpen(true)}>
            <CalendarClock /> {t('reports.button')}
          </Button>
        )}
        {canExport && (
          <DropdownMenu>
            <DropdownMenuTrigger asChild>
              <Button variant="outline" size="sm" loading={exporter.isPending}>
                {!exporter.isPending && <Download />} {t('browser.export')}
              </Button>
            </DropdownMenuTrigger>
            <DropdownMenuContent align="start">
              <DropdownMenuItem onSelect={() => runExport('xlsx')}>
                {t('data.exportXlsx')}
              </DropdownMenuItem>
              <DropdownMenuItem onSelect={() => runExport('csv')}>
                {t('data.exportCsv')}
              </DropdownMenuItem>
            </DropdownMenuContent>
          </DropdownMenu>
        )}
        <DropdownMenu>
          <DropdownMenuTrigger asChild>
            <Button variant="outline" size="sm">
              <Columns3 /> {t('data.columns')}
            </Button>
          </DropdownMenuTrigger>
          <DropdownMenuContent align="start">
            {table
              .getAllLeafColumns()
              .filter((c) => c.getCanHide())
              .map((c) => (
                <DropdownMenuCheckboxItem
                  key={c.id}
                  checked={c.getIsVisible()}
                  onCheckedChange={(v) => c.toggleVisibility(v)}
                  onSelect={(e) => e.preventDefault()}
                >
                  {(c.columnDef.meta as FieldView | undefined)?.label ?? c.id}
                </DropdownMenuCheckboxItem>
              ))}
          </DropdownMenuContent>
        </DropdownMenu>
        <div className="ms-auto flex items-center gap-2">
          {canDelete && selectedIds.length > 0 && (
            <Button variant="destructive" size="sm" onClick={() => setBulkOpen(true)}>
              <Trash2 /> {t('data.bulkDelete')} ({selectedIds.length})
            </Button>
          )}
          {can('POST') && (
            <Button
              size="sm"
              onClick={() => {
                setEditing(null)
                setFormOpen(true)
              }}
            >
              <Plus /> {t('data.add')}
            </Button>
          )}
        </div>
      </div>
      {asking && (
        <AskPanel
          resource={resource}
          onClose={() => setAsking(false)}
          onReview={review}
          onApply={({ filters, sort }) => {
            setQuery((q) => ({ ...q, filters, sort, page: 1 }))
            setSelection({})
            if (filters.length) setShowFilters(true)
            toast.success(t('ai.applied'))
          }}
        />
      )}
      {showInsights && (
        <ResourceInsights
          resource={resource}
          search={query.search}
          filters={query.filters}
          onDrill={(extra) => {
            const fields = new Set(extra.map((f) => f.field))
            setQuery((q) => ({
              ...q,
              page: 1,
              filters: [...q.filters.filter((f) => !fields.has(f.field)), ...extra],
            }))
            setShowFilters(true)
          }}
        />
      )}
      {showFilters && (
        <div className="mb-3">
          <FilterPanel
            key={JSON.stringify(query.filters)}
            fields={resource.fields}
            filters={query.filters}
            onApply={setFilters}
          />
        </div>
      )}
      <ErrorMessage error={error} className="mb-3" />

      <Card
        className={cn(
          'overflow-x-auto',
          isFetching && !isLoading && 'opacity-70 transition-opacity',
        )}
      >
        <table className="w-full text-sm">
          <thead className="text-muted-foreground border-b text-xs">
            {table.getHeaderGroups().map((group) => (
              <tr key={group.id}>
                {group.headers.map((header) => {
                  const field = header.column.columnDef.meta as FieldView | undefined
                  const direction =
                    field && query.sort?.field === field.name ? query.sort.direction : null
                  return (
                    <th
                      key={header.id}
                      className="px-3 py-2.5 text-start font-medium whitespace-nowrap"
                    >
                      {field?.sortable ? (
                        <button
                          type="button"
                          className="hover:text-foreground inline-flex items-center gap-1"
                          onClick={() => toggleSort(field)}
                        >
                          {flexRender(header.column.columnDef.header, header.getContext())}
                          <SortIcon direction={direction} />
                        </button>
                      ) : (
                        flexRender(header.column.columnDef.header, header.getContext())
                      )}
                    </th>
                  )
                })}
              </tr>
            ))}
          </thead>
          <tbody className="divide-y">
            {isLoading
              ? Array.from({ length: 6 }, (_, i) => (
                  <tr key={i}>
                    <td colSpan={columns.length} className="px-3 py-2">
                      <Skeleton className="h-6" />
                    </td>
                  </tr>
                ))
              : table.getRowModel().rows.map((row) => (
                  <tr
                    key={row.id}
                    className={cn('hover:bg-accent/30', row.getIsSelected() && 'bg-accent/50')}
                  >
                    {row.getVisibleCells().map((cell) => (
                      <td key={cell.id} className="px-3 py-2">
                        {flexRender(cell.column.columnDef.cell, cell.getContext())}
                      </td>
                    ))}
                  </tr>
                ))}
          </tbody>
        </table>
        {!isLoading && data?.items.length === 0 && (
          <div className="p-6">
            <EmptyState title={t('data.empty')} />
          </div>
        )}
      </Card>

      <div className="mt-3 flex flex-wrap items-center justify-between gap-2 text-sm">
        <span className="text-muted-foreground">
          {data ? t('data.records', { count: data.total }) : ''}
          {selectedIds.length > 0 && ` · ${t('data.selected', { count: selectedIds.length })}`}
        </span>
        <div className="flex items-center gap-2">
          <span className="text-muted-foreground">
            {t('data.page', { page: query.page, pages })}
          </span>
          <Button
            variant="outline"
            size="sm"
            disabled={query.page <= 1}
            onClick={() => setQuery((q) => ({ ...q, page: q.page - 1 }))}
          >
            {t('data.previous')}
          </Button>
          <Button
            variant="outline"
            size="sm"
            disabled={query.page >= pages}
            onClick={() => setQuery((q) => ({ ...q, page: q.page + 1 }))}
          >
            {t('data.next')}
          </Button>
        </div>
      </div>

      {showActivity && (
        <ActivityFeed
          className="mt-6"
          resourceId={resource.id}
          title={t('activity.recentChangesTo', { resource: resource.label })}
          limit={6}
        />
      )}

      <RecordFormDialog
        resourceId={resource.id}
        fields={resource.fields}
        record={editing}
        open={formOpen}
        proposed={proposed}
        onOpenChange={(open) => {
          setFormOpen(open)
          if (!open) setProposed(null)
        }}
      />
      <ConfirmDialog
        open={deleting !== null}
        onOpenChange={(o) => !o && setDeleting(null)}
        title={t('data.delete')}
        description={t('data.deleteConfirm', { resource: resource.label })}
        confirmLabel={t('common.delete')}
        loading={remove.isPending}
        error={remove.error}
        onConfirm={() =>
          deleting?.id &&
          remove.mutate(deleting.id, {
            onSuccess: (result) => {
              if (isSubmitted(result)) toast.info(t('approvals.submitted'))
              else toast.success(t('data.deleted'))
              setDeleting(null)
            },
          })
        }
      />
      {showActivity && (
        <AlertsDialog
          resource={resource}
          filters={query.filters}
          open={alertsOpen}
          onOpenChange={setAlertsOpen}
        />
      )}
      {showActivity && canExport && (
        <ReportsDialog
          resource={resource}
          filters={query.filters}
          sort={query.sort}
          search={search}
          open={reportsOpen}
          onOpenChange={setReportsOpen}
        />
      )}
      <BulkDeleteDialog
        open={bulkOpen}
        onOpenChange={(o) => {
          setBulkOpen(o)
          if (!o) bulk.reset()
        }}
        ids={selectedIds}
        resourceLabel={resource.label}
        bulk={bulk}
        onDone={() => setSelection({})}
      />
    </>
  )
}

function BulkDeleteDialog({
  open,
  onOpenChange,
  ids,
  resourceLabel,
  bulk,
  onDone,
}: {
  open: boolean
  onOpenChange: (open: boolean) => void
  ids: string[]
  resourceLabel: string
  bulk: ReturnType<typeof useBulkDelete>
  onDone: () => void
}) {
  const { t } = useTranslation()
  const { mutate } = bulk
  // Preview first: the server reports how many of the selected records still exist.
  useEffect(() => {
    if (open && ids.length) mutate({ ids })
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [open])
  const matched =
    bulk.data && 'executed' in bulk.data && !bulk.data.executed ? bulk.data.matched : undefined
  return (
    <ConfirmDialog
      open={open}
      onOpenChange={onOpenChange}
      title={t('data.bulkTitle', { count: ids.length })}
      description={
        matched === undefined
          ? t('common.loading')
          : t('data.bulkPreview', { count: matched, resource: resourceLabel })
      }
      confirmLabel={t('common.delete')}
      typeToConfirm="DELETE"
      typeLabel={t('data.bulkType')}
      loading={bulk.isPending}
      error={bulk.error}
      onConfirm={() =>
        mutate(
          { ids, confirm: 'DELETE' },
          {
            onSuccess: (r) => {
              if (isSubmitted(r)) toast.info(t('approvals.submitted'))
              else toast.success(t('data.bulkDone', { count: r.deleted }))
              onDone()
              onOpenChange(false)
            },
          },
        )
      }
    />
  )
}

export function DataTablePage() {
  const { t } = useTranslation()
  const { resourceId } = useParams()
  const { data: resource, isLoading, error } = useResourceView(resourceId)
  if (isLoading) return <Skeleton className="h-64" />
  if (error || !resource) return <ErrorMessage error={error} />
  const readOnly = resource.operations.length === 1
  return (
    <>
      <PageHeader
        title={resource.label}
        description={readOnly ? t('data.readOnly') : undefined}
        actions={<AccessLabel operations={resource.operations} className="text-sm" />}
      />
      <DataTable key={resource.id} resource={resource} />
    </>
  )
}
