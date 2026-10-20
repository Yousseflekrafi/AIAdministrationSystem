import * as DialogPrimitive from '@radix-ui/react-dialog'
import { X } from 'lucide-react'
import type { ReactNode } from 'react'
import { useTranslation } from 'react-i18next'

/** The sidebar as a slide-in drawer on small screens (closes on overlay, Escape or ✕). */
export function MobileNav({
  open,
  onOpenChange,
  title,
  children,
}: {
  open: boolean
  onOpenChange: (open: boolean) => void
  title: string
  children: ReactNode
}) {
  const { t } = useTranslation()
  return (
    <DialogPrimitive.Root open={open} onOpenChange={onOpenChange}>
      <DialogPrimitive.Portal>
        <DialogPrimitive.Overlay className="overlay-in fixed inset-0 z-40 bg-black/40 md:hidden" />
        <DialogPrimitive.Content
          className="drawer-in fixed inset-y-0 start-0 z-50 flex max-w-[85vw] shadow-xl md:hidden"
          aria-describedby={undefined}
        >
          <DialogPrimitive.Title className="sr-only">{title}</DialogPrimitive.Title>
          {children}
          <DialogPrimitive.Close
            className="text-muted-foreground hover:bg-accent hover:text-foreground absolute end-2 top-3 rounded-md p-2"
            aria-label={t('nav.closeMenu')}
          >
            <X className="size-4" />
          </DialogPrimitive.Close>
        </DialogPrimitive.Content>
      </DialogPrimitive.Portal>
    </DialogPrimitive.Root>
  )
}
