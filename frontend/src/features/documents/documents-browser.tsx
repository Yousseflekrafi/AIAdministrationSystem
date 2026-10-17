import { Download, FileText, Folder, FolderOpen, Pencil, Tag, Trash2, Upload } from 'lucide-react'
import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { toast } from 'sonner'

import { Button } from '@/components/ui/button'
import { Card } from '@/components/ui/card'
import { ConfirmDialog } from '@/components/ui/confirm-dialog'
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogHeader,
  DialogTitle,
} from '@/components/ui/dialog'
import { ErrorMessage } from '@/components/ui/error-message'
import { Input, NativeSelect, Textarea } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
import { Badge, EmptyState, Skeleton } from '@/components/ui/misc'
import { FilterInput } from '@/components/ui/toolbar'
import { apiGetFile, saveBlob } from '@/lib/api'
import { formatBytes, formatDate } from '@/lib/format'
import { cn } from '@/lib/utils'

import {
  type DocumentItem,
  useDeleteDocument,
  useDocuments,
  useUpdateDocument,
  useUploadDocument,
} from './api'

const ACCEPT =
  '.pdf,.png,.jpg,.jpeg,.gif,.webp,.txt,.md,.csv,.json,.docx,.xlsx,.pptx,.odt,.ods,.odp,.zip'

function UploadDialog({
  base,
  open,
  onOpenChange,
  folders,
  defaultFolder,
  organizations,
}: {
  base: string
  open: boolean
  onOpenChange: (open: boolean) => void
  folders: string[]
  defaultFolder: string
  organizations?: { id: string; name: string }[]
}) {
  const { t } = useTranslation()
  const upload = useUploadDocument(base)
  const [file, setFile] = useState<File | null>(null)
  const [title, setTitle] = useState('')
  const [folder, setFolder] = useState(defaultFolder)
  const [tags, setTags] = useState('')
  const [description, setDescription] = useState('')
  const [organizationId, setOrganizationId] = useState('')
  const submit = () => {
    if (!file) return
    const form = new FormData()
    form.append('file', file)
    form.append('title', title)
    form.append('folder', folder)
    form.append('tags', tags)
    form.append('description', description)
    if (organizationId) form.append('organization_id', organizationId)
    upload.mutate(form, {
      onSuccess: () => {
        toast.success(t('documents.uploaded', { name: file.name }))
        onOpenChange(false)
      },
    })
  }
  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="max-w-lg">
        <DialogHeader>
          <DialogTitle>{t('documents.upload')}</DialogTitle>
          <DialogDescription>{t('documents.uploadHint')}</DialogDescription>
        </DialogHeader>
        <form
          className="space-y-3"
          onSubmit={(e) => {
            e.preventDefault()
            submit()
          }}
        >
          <ErrorMessage error={upload.error} />
          <div className="space-y-1.5">
            <Label htmlFor="doc-file">{t('documents.file')}</Label>
            <Input
              id="doc-file"
              type="file"
              accept={ACCEPT}
              onChange={(e) => setFile(e.target.files?.[0] ?? null)}
            />
          </div>
          <div className="space-y-1.5">
            <Label htmlFor="doc-title">{t('documents.titleLabel')}</Label>
            <Input
              id="doc-title"
              value={title}
              maxLength={255}
              placeholder={file?.name.replace(/\.[^.]+$/, '') ?? ''}
              onChange={(e) => setTitle(e.target.value)}
            />
          </div>
          <div className="grid gap-3 sm:grid-cols-2">
            <div className="space-y-1.5">
              <Label htmlFor="doc-folder">{t('documents.folder')}</Label>
              <Input
                id="doc-folder"
                list="doc-folders"
                value={folder}
                maxLength={320}
                placeholder={t('documents.folderPlaceholder')}
                onChange={(e) => setFolder(e.target.value)}
              />
              <datalist id="doc-folders">
                {folders.map((f) => (
                  <option key={f} value={f} />
                ))}
              </datalist>
            </div>
            <div className="space-y-1.5">
              <Label htmlFor="doc-tags">{t('documents.tags')}</Label>
              <Input
                id="doc-tags"
                value={tags}
                placeholder={t('documents.tagsPlaceholder')}
                onChange={(e) => setTags(e.target.value)}
              />
            </div>
          </div>
          {organizations && (
            <div className="space-y-1.5">
              <Label htmlFor="doc-org">{t('documents.company')}</Label>
              <NativeSelect
                id="doc-org"
                value={organizationId}
                onChange={(e) => setOrganizationId(e.target.value)}
              >
                <option value="">{t('documents.noCompany')}</option>
                {organizations.map((o) => (
                  <option key={o.id} value={o.id}>
                    {o.name}
                  </option>
                ))}
              </NativeSelect>
            </div>
          )}
          <div className="space-y-1.5">
            <Label htmlFor="doc-description">{t('documents.descriptionLabel')}</Label>
            <Textarea
              id="doc-description"
              rows={2}
              maxLength={2000}
              value={description}
              onChange={(e) => setDescription(e.target.value)}
            />
          </div>
          <div className="flex justify-end gap-2">
            <Button type="button" variant="outline" onClick={() => onOpenChange(false)}>
              {t('common.cancel')}
            </Button>
            <Button type="submit" loading={upload.isPending} disabled={!file}>
              {!upload.isPending && <Upload />} {t('documents.uploadButton')}
            </Button>
          </div>
        </form>
      </DialogContent>
    </Dialog>
  )
}

function EditDialog({
  base,
  doc,
  folders,
  onClose,
}: {
  base: string
  doc: DocumentItem | null
  folders: string[]
  onClose: () => void
}) {
  const { t } = useTranslation()
  const update = useUpdateDocument(base)
  const [title, setTitle] = useState(doc?.title ?? '')
  const [folder, setFolder] = useState(doc?.folder ?? '')
  const [tags, setTags] = useState(doc?.tags.join(', ') ?? '')
  const [description, setDescription] = useState(doc?.description ?? '')
  return (
    <Dialog open={doc !== null} onOpenChange={(open) => !open && onClose()}>
      <DialogContent className="max-w-lg">
        <DialogHeader>
          <DialogTitle>{t('documents.edit')}</DialogTitle>
          <DialogDescription>{doc?.filename}</DialogDescription>
        </DialogHeader>
        <form
          className="space-y-3"
          onSubmit={(e) => {
            e.preventDefault()
            if (!doc) return
            update.mutate(
              {
                id: doc.id,
                title,
                folder,
                description,
                tags: tags
                  .split(',')
                  .map((x) => x.trim())
                  .filter(Boolean),
              },
              {
                onSuccess: () => {
                  toast.success(t('documents.saved'))
                  onClose()
                },
              },
            )
          }}
        >
          <ErrorMessage error={update.error} />
          <div className="space-y-1.5">
            <Label htmlFor="edit-title">{t('documents.titleLabel')}</Label>
            <Input id="edit-title" value={title} onChange={(e) => setTitle(e.target.value)} />
          </div>
          <div className="grid gap-3 sm:grid-cols-2">
            <div className="space-y-1.5">
              <Label htmlFor="edit-folder">{t('documents.folder')}</Label>
              <Input
                id="edit-folder"
                list="edit-folders"
                value={folder}
                onChange={(e) => setFolder(e.target.value)}
              />
              <datalist id="edit-folders">
                {folders.map((f) => (
                  <option key={f} value={f} />
                ))}
              </datalist>
            </div>
            <div className="space-y-1.5">
              <Label htmlFor="edit-tags">{t('documents.tags')}</Label>
              <Input id="edit-tags" value={tags} onChange={(e) => setTags(e.target.value)} />
            </div>
          </div>
          <div className="space-y-1.5">
            <Label htmlFor="edit-description">{t('documents.descriptionLabel')}</Label>
            <Textarea
              id="edit-description"
              rows={2}
              value={description}
              onChange={(e) => setDescription(e.target.value)}
            />
          </div>
          <div className="flex justify-end gap-2">
            <Button type="button" variant="outline" onClick={onClose}>
              {t('common.cancel')}
            </Button>
            <Button type="submit" loading={update.isPending}>
              {t('documents.save')}
            </Button>
          </div>
        </form>
      </DialogContent>
    </Dialog>
  )
}

/**
 * A folder tree, tags, search and a file list with upload / download / edit / delete.
 * Permissions are enforced by the server; the props only hide refused buttons.
 */
export function DocumentsBrowser({
  base,
  canUpload,
  canChange,
  organizations,
  emptyHint,
}: {
  base: string
  canUpload: boolean
  canChange: (doc: DocumentItem) => boolean
  /** Platform archive: link a file to a company. */
  organizations?: { id: string; name: string }[]
  emptyHint?: string
}) {
  const { t } = useTranslation()
  const [folder, setFolder] = useState<string | null>(null)
  const [tag, setTag] = useState<string | null>(null)
  const [search, setSearch] = useState('')
  const [uploading, setUploading] = useState(false)
  const [editing, setEditing] = useState<DocumentItem | null>(null)
  const [deleting, setDeleting] = useState<DocumentItem | null>(null)
  const remove = useDeleteDocument(base)
  const { data, isLoading, error } = useDocuments(base, {
    folder: folder ?? undefined,
    tag: tag ?? undefined,
    search: search.trim() || undefined,
  })
  const folders = data?.folders ?? []
  // Show every level ("Contracts" and "Contracts/2026"), sorted as a tree.
  const tree = [
    ...new Set(
      folders.flatMap((f) => f.split('/').map((_, i, parts) => parts.slice(0, i + 1).join('/'))),
    ),
  ].sort()
  const download = async (doc: DocumentItem) => {
    try {
      const { blob, filename } = await apiGetFile(`${base}/${doc.id}/download`)
      saveBlob(blob, filename)
    } catch {
      toast.error(t('documents.downloadFailed'))
    }
  }

  return (
    <div className="grid gap-4 lg:grid-cols-[240px_1fr]">
      <Card className="h-fit p-3">
        <nav aria-label={t('documents.folders')} className="space-y-0.5 text-sm">
          <button
            type="button"
            onClick={() => setFolder(null)}
            className={cn(
              'flex w-full items-center gap-2 rounded-md px-2 py-1.5 text-start',
              folder === null ? 'bg-accent font-medium' : 'hover:bg-accent/60',
            )}
          >
            <FolderOpen className="size-4" aria-hidden /> {t('documents.allFiles')}
          </button>
          {tree.map((f) => {
            const depth = f.split('/').length - 1
            return (
              <button
                key={f}
                type="button"
                onClick={() => setFolder(f)}
                style={{ paddingInlineStart: `${0.5 + depth * 0.9}rem` }}
                className={cn(
                  'flex w-full items-center gap-2 truncate rounded-md py-1.5 pe-2 text-start',
                  folder === f ? 'bg-accent font-medium' : 'hover:bg-accent/60',
                )}
              >
                <Folder className="size-4 shrink-0" aria-hidden />
                <span className="truncate">{f.split('/').pop()}</span>
              </button>
            )
          })}
        </nav>
        {(data?.tags.length ?? 0) > 0 && (
          <div className="mt-3 border-t pt-3">
            <p className="text-muted-foreground mb-2 flex items-center gap-1 text-xs">
              <Tag className="size-3" aria-hidden /> {t('documents.tags')}
            </p>
            <div className="flex flex-wrap gap-1">
              {data?.tags.map((x) => (
                <button key={x} type="button" onClick={() => setTag(tag === x ? null : x)}>
                  <Badge tone={tag === x ? 'primary' : 'neutral'} className="font-normal">
                    {x}
                  </Badge>
                </button>
              ))}
            </div>
          </div>
        )}
        {data && (
          <p className="text-muted-foreground mt-3 border-t pt-3 text-xs">
            {t('documents.used', { size: formatBytes(data.total_bytes) })}
          </p>
        )}
      </Card>

      <div className="min-w-0 space-y-3">
        <div className="flex flex-wrap items-center gap-2">
          <FilterInput value={search} onChange={setSearch} placeholder={t('documents.search')} />
          {folder && <Badge className="font-normal">{folder}</Badge>}
          {canUpload && (
            <Button className="ms-auto" onClick={() => setUploading(true)}>
              <Upload /> {t('documents.upload')}
            </Button>
          )}
        </div>
        <ErrorMessage error={error} />
        {isLoading ? (
          <Skeleton className="h-48" />
        ) : !data?.items.length ? (
          <EmptyState
            icon={<FileText />}
            title={t('documents.empty')}
            description={emptyHint ?? t('documents.emptyHint')}
          />
        ) : (
          <Card className="overflow-x-auto">
            <table className="w-full text-sm">
              <thead className="text-muted-foreground border-b text-xs">
                <tr>
                  {[
                    'name',
                    'folder',
                    ...(organizations ? ['company'] : []),
                    'size',
                    'added',
                    '',
                  ].map((h) => (
                    <th key={h} className="px-4 py-2.5 text-start font-medium">
                      {h ? t(`documents.col.${h}`) : ''}
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody className="divide-y">
                {data.items.map((d) => (
                  <tr key={d.id} className="hover:bg-accent/30 align-top">
                    <td className="px-4 py-2.5">
                      <span className="flex items-center gap-2 font-medium">
                        <FileText className="text-muted-foreground size-4 shrink-0" aria-hidden />
                        {d.title}
                      </span>
                      <span className="text-muted-foreground block text-xs">{d.filename}</span>
                      {d.tags.length > 0 && (
                        <span className="mt-1 flex flex-wrap gap-1">
                          {d.tags.map((x) => (
                            <Badge key={x} className="font-normal">
                              {x}
                            </Badge>
                          ))}
                        </span>
                      )}
                    </td>
                    <td className="text-muted-foreground px-4 py-2.5">{d.folder || '—'}</td>
                    {organizations && (
                      <td className="text-muted-foreground px-4 py-2.5">
                        {d.organization_name ?? '—'}
                      </td>
                    )}
                    <td className="px-4 py-2.5 whitespace-nowrap tabular-nums">
                      {formatBytes(d.size_bytes)}
                    </td>
                    <td className="text-muted-foreground px-4 py-2.5 whitespace-nowrap">
                      {formatDate(d.created_at)}
                      <span className="block text-xs">{d.uploaded_by_name ?? ''}</span>
                    </td>
                    <td className="px-2 py-2 whitespace-nowrap">
                      <Button
                        size="icon"
                        variant="ghost"
                        aria-label={t('documents.download', { name: d.title })}
                        onClick={() => void download(d)}
                      >
                        <Download />
                      </Button>
                      {canChange(d) && (
                        <>
                          <Button
                            size="icon"
                            variant="ghost"
                            aria-label={t('documents.edit')}
                            onClick={() => setEditing(d)}
                          >
                            <Pencil />
                          </Button>
                          <Button
                            size="icon"
                            variant="ghost"
                            aria-label={t('documents.delete')}
                            onClick={() => setDeleting(d)}
                          >
                            <Trash2 />
                          </Button>
                        </>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </Card>
        )}
      </div>

      {uploading && (
        <UploadDialog
          base={base}
          open={uploading}
          onOpenChange={setUploading}
          folders={folders}
          defaultFolder={folder ?? ''}
          organizations={organizations}
        />
      )}
      <EditDialog
        key={editing?.id ?? 'none'}
        base={base}
        doc={editing}
        folders={folders}
        onClose={() => setEditing(null)}
      />
      <ConfirmDialog
        open={deleting !== null}
        onOpenChange={(open) => !open && setDeleting(null)}
        title={t('documents.deleteTitle')}
        description={t('documents.deleteBody', { name: deleting?.title ?? '' })}
        confirmLabel={t('documents.delete')}
        destructive
        loading={remove.isPending}
        error={remove.error}
        onConfirm={() =>
          deleting &&
          remove.mutate(deleting.id, {
            onSuccess: () => {
              toast.success(t('documents.deleted'))
              setDeleting(null)
            },
          })
        }
      />
    </div>
  )
}
