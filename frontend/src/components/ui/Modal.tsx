import React, { useEffect, useRef } from 'react'
import { X } from 'lucide-react'

export interface ModalProps {
  isOpen: boolean
  onClose: () => void
  title: string
  description?: string
  children: React.ReactNode
  size?: 'sm' | 'md' | 'lg'
  footer?: React.ReactNode
}

const sizeClass = {
  sm: 'md:max-w-sm',
  md: 'md:max-w-lg',
  lg: 'md:max-w-2xl',
}

export function Modal({
  isOpen,
  onClose,
  title,
  description,
  children,
  size = 'md',
  footer,
}: ModalProps) {
  const overlayRef = useRef<HTMLDivElement>(null)

  useEffect(() => {
    if (isOpen) {
      document.body.style.overflow = 'hidden'
    } else {
      document.body.style.overflow = ''
    }
    return () => {
      document.body.style.overflow = ''
    }
  }, [isOpen])

  useEffect(() => {
    const handleEsc = (e: KeyboardEvent) => {
      if (e.key === 'Escape') onClose()
    }
    if (isOpen) window.addEventListener('keydown', handleEsc)
    return () => window.removeEventListener('keydown', handleEsc)
  }, [isOpen, onClose])

  if (!isOpen) return null

  return (
    <div
      ref={overlayRef}
      className="fixed inset-0 z-50 flex items-end md:items-center justify-center p-0 md:p-4 bg-black/50 backdrop-blur-[2px]"
      onClick={(e) => {
        if (e.target === overlayRef.current) onClose()
      }}
    >
      <div
        className={[
          'w-full rounded-t-2xl rounded-b-none md:rounded-2xl bg-white dark:bg-slate-900 border-t md:border border-transparent dark:border-slate-800 shadow-2xl flex flex-col max-h-[88dvh] md:max-h-[90vh] overflow-hidden',
          sizeClass[size],
        ].join(' ')}
      >
        {/* Mobile drag handle indicator */}
        <div className="md:hidden pt-2.5 pb-1 flex justify-center shrink-0" aria-hidden="true">
          <div className="w-10 h-1 rounded-full bg-slate-300 dark:bg-slate-700" />
        </div>

        {/* Header */}
        <div className="shrink-0 flex items-start justify-between gap-3 px-4 py-3.5 md:px-6 md:py-4 border-b border-slate-100 dark:border-slate-800">
          <div className="min-w-0">
            <h2 className="text-base font-semibold text-slate-800 dark:text-slate-100">{title}</h2>
            {description && (
              <p className="text-xs text-slate-500 dark:text-slate-400 mt-0.5">{description}</p>
            )}
          </div>
          <button
            type="button"
            onClick={onClose}
            aria-label="Close modal"
            className="min-h-[44px] min-w-[44px] md:min-h-0 md:min-w-0 md:p-1.5 -mr-2 -mt-1.5 md:m-0 flex items-center justify-center rounded-lg text-slate-400 hover:text-slate-600 hover:bg-slate-100 dark:hover:text-slate-200 dark:hover:bg-slate-800 transition-colors shrink-0"
          >
            <X size={18} />
          </button>
        </div>

        {/* Body */}
        <div
          className={[
            'px-4 pt-4 md:px-6 md:py-5 overflow-y-auto flex-1 min-h-0 text-slate-700 dark:text-slate-200',
            footer ? 'pb-4' : 'pb-[max(1rem,env(safe-area-inset-bottom))] md:pb-5',
          ].join(' ')}
        >
          {children}
        </div>

        {/* Footer */}
        {footer && (
          <div className="shrink-0 flex flex-wrap items-center justify-end gap-2 md:gap-3 px-4 pt-3.5 pb-[max(1rem,env(safe-area-inset-bottom))] md:px-6 md:py-4 border-t border-slate-100 dark:border-slate-800 bg-slate-50/50 dark:bg-slate-950/60 md:rounded-b-2xl">
            {footer}
          </div>
        )}
      </div>
    </div>
  )
}
