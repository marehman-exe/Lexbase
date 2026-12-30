import { useCallback, useId, useLayoutEffect, useRef, useState } from 'react'
import { createPortal } from 'react-dom'

export interface DropdownItem {
  label: string
  value?: string
  disabled?: boolean
  danger?: boolean
  onSelect?: () => void
}

interface Props {
  ariaLabel: string
  items: DropdownItem[]
  trigger: React.ReactNode
  value?: string
  onChange?: (value: string) => void
  id?: string
  ariaDescribedBy?: string
  rootClassName?: string
  triggerClassName?: string
  align?: 'start' | 'end'
  onTriggerRef?: (element: HTMLButtonElement | null) => void
}

interface MenuPosition {
  top: number
  left: number
  width: number
  maxHeight: number
}

export default function DropdownMenu({
  ariaLabel,
  items,
  trigger,
  value,
  onChange,
  id,
  ariaDescribedBy,
  rootClassName = '',
  triggerClassName = '',
  align = 'start',
  onTriggerRef,
}: Props) {
  const isSelect = onChange !== undefined
  const menuId = useId()
  const triggerRef = useRef<HTMLButtonElement>(null)
  const wrapperRef = useRef<HTMLDivElement>(null)
  const menuRef = useRef<HTMLDivElement>(null)
  const [open, setOpen] = useState(false)
  const [hasOpened, setHasOpened] = useState(false)
  const [activeIndex, setActiveIndex] = useState(0)
  const [position, setPosition] = useState<MenuPosition | null>(null)
  const enabledIndices = items
    .map((item, index) => item.disabled ? -1 : index)
    .filter(index => index >= 0)

  const selectedIndex = items.findIndex(item => item.value === value)
  const initialIndex = enabledIndices.includes(selectedIndex)
    ? selectedIndex
    : enabledIndices[0] ?? 0

  const updatePosition = useCallback(() => {
    const triggerElement = triggerRef.current
    if (!triggerElement) return

    const rect = triggerElement.getBoundingClientRect()
    const maxWidth = Math.max(1, window.innerWidth - 16)
    const measuredWidth = menuRef.current?.getBoundingClientRect().width ?? 160
    const width = Math.min(Math.max(rect.width, measuredWidth, 160), maxWidth)
    const measuredHeight = menuRef.current?.scrollHeight ?? Math.min(items.length * 36 + 8, 280)
    const height = Math.min(measuredHeight, 280)
    const spaceBelow = Math.max(0, window.innerHeight - rect.bottom - 8)
    const spaceAbove = Math.max(0, rect.top - 8)
    const placeBelow = spaceBelow >= Math.min(height, 160) || spaceBelow >= spaceAbove
    const maxHeight = Math.max(1, Math.min(height, placeBelow ? spaceBelow : spaceAbove))
    const rawLeft = align === 'end' ? rect.right - width : rect.left
    const left = Math.min(Math.max(rawLeft, 8), window.innerWidth - width - 8)
    const top = placeBelow
      ? Math.min(rect.bottom + 4, window.innerHeight - maxHeight - 8)
      : Math.max(8, rect.top - maxHeight - 4)

    setPosition({ top, left, width, maxHeight })
  }, [align, items.length])

  const close = useCallback((restoreFocus = false) => {
    setOpen(false)
    if (restoreFocus) {
      window.requestAnimationFrame(() => triggerRef.current?.focus())
    }
  }, [])

  const focusItem = useCallback((index: number) => {
    if (!enabledIndices.length) return
    const enabledIndex = enabledIndices.includes(index)
      ? index
      : enabledIndices.find(nextIndex => nextIndex > index) ?? enabledIndices[0]
    setActiveIndex(enabledIndex)
    window.requestAnimationFrame(() => {
      menuRef.current
        ?.querySelector<HTMLButtonElement>(`[data-dropdown-index="${enabledIndex}"]`)
        ?.focus()
    })
  }, [enabledIndices])

  const openMenu = useCallback((index = initialIndex) => {
    setHasOpened(true)
    setOpen(true)
    focusItem(index)
  }, [focusItem, initialIndex])

  useLayoutEffect(() => {
    if (!open) return
    updatePosition()

    const closeOnOutsidePointer = (event: PointerEvent) => {
      const target = event.target
      if (
        target instanceof Node
        && !wrapperRef.current?.contains(target)
        && !menuRef.current?.contains(target)
      ) close()
    }
    document.addEventListener('pointerdown', closeOnOutsidePointer)
    window.addEventListener('resize', updatePosition)
    window.addEventListener('scroll', updatePosition, true)
    return () => {
      document.removeEventListener('pointerdown', closeOnOutsidePointer)
      window.removeEventListener('resize', updatePosition)
      window.removeEventListener('scroll', updatePosition, true)
    }
  }, [close, open, updatePosition])

  function handleTriggerKeyDown(event: React.KeyboardEvent<HTMLButtonElement>) {
    if (event.key === 'ArrowDown' || event.key === 'Enter' || event.key === ' ') {
      event.preventDefault()
      if (open) focusItem(activeIndex)
      else openMenu(initialIndex)
    } else if (event.key === 'ArrowUp') {
      event.preventDefault()
      openMenu(isSelect ? initialIndex : enabledIndices.at(-1) ?? initialIndex)
    } else if (event.key === 'Escape' && open) {
      event.preventDefault()
      close(true)
    }
  }

  function handleMenuKeyDown(event: React.KeyboardEvent<HTMLDivElement>) {
    if (event.key === 'Escape') {
      event.preventDefault()
      close(true)
      return
    }
    if (event.key === 'Tab') {
      close()
      const triggerElement = triggerRef.current
      if (!triggerElement) return
      const focusable = Array.from(document.querySelectorAll<HTMLElement>(
        'a[href], button:not([disabled]), input:not([disabled]), select:not([disabled]), textarea:not([disabled]), [tabindex]:not([tabindex="-1"])',
      )).filter(element =>
        !menuRef.current?.contains(element)
        && !element.closest('[inert]')
        && element.getClientRects().length > 0,
      )
      const triggerIndex = focusable.indexOf(triggerElement)
      const next = focusable[triggerIndex + (event.shiftKey ? -1 : 1)]
      if (next) {
        event.preventDefault()
        next.focus()
      }
      return
    }
    if (!enabledIndices.length) return
    if (event.key === 'ArrowDown' || event.key === 'ArrowUp') {
      event.preventDefault()
      const currentPosition = enabledIndices.indexOf(activeIndex)
      const direction = event.key === 'ArrowDown' ? 1 : -1
      const nextPosition = (currentPosition + direction + enabledIndices.length) % enabledIndices.length
      focusItem(enabledIndices[nextPosition])
    } else if (event.key === 'Home') {
      event.preventDefault()
      focusItem(enabledIndices[0])
    } else if (event.key === 'End') {
      event.preventDefault()
      focusItem(enabledIndices.at(-1) ?? initialIndex)
    }
  }

  function selectItem(item: DropdownItem) {
    if (item.disabled) return
    if (item.value !== undefined) onChange?.(item.value)
    else item.onSelect?.()
    close(true)
  }

  const selectedItem = items.find(item => item.value === value)
  const menu = hasOpened ? createPortal(
    <div
      ref={menuRef}
      id={menuId}
      role="menu"
      aria-label={ariaLabel}
      aria-hidden={!open}
      inert={!open}
      data-open={open}
      className="dropdown-menu"
      onKeyDown={handleMenuKeyDown}
      style={position ? {
        top: position.top,
        left: position.left,
        width: position.width,
        maxHeight: position.maxHeight,
      } : undefined}
    >
      {items.map((item, index) => {
        const selected = isSelect && item.value === value
        return (
          <button
            key={item.value ?? item.label}
            type="button"
            role={isSelect ? 'menuitemradio' : 'menuitem'}
            aria-checked={isSelect ? selected : undefined}
            aria-disabled={item.disabled || undefined}
            disabled={item.disabled}
            data-dropdown-index={index}
            className={`dropdown-menu-item${selected ? ' is-selected' : ''}${item.danger ? ' is-danger' : ''}`}
            onFocus={() => setActiveIndex(index)}
            onClick={() => selectItem(item)}
          >
            <span>{item.label}</span>
            {selected && <span className="dropdown-check" aria-hidden="true">✓</span>}
          </button>
        )
      })}
    </div>,
    document.body,
  ) : null

  return (
    <div ref={wrapperRef} className={`dropdown-root ${rootClassName}`.trim()}>
      <button
        id={id}
        ref={element => {
          triggerRef.current = element
          onTriggerRef?.(element)
        }}
        type="button"
        className={`dropdown-trigger ${triggerClassName}`.trim()}
        aria-label={ariaLabel}
        aria-describedby={ariaDescribedBy}
        aria-haspopup="menu"
        aria-expanded={open}
        aria-controls={hasOpened ? menuId : undefined}
        title={isSelect ? selectedItem?.label : undefined}
        onClick={() => open ? close() : openMenu(initialIndex)}
        onKeyDown={handleTriggerKeyDown}
      >
        <span className="dropdown-trigger-content">{isSelect ? selectedItem?.label ?? value : trigger}</span>
        {isSelect && (
          <svg className="dropdown-chevron" width="12" height="12" viewBox="0 0 16 16"
               fill="none" stroke="currentColor" strokeWidth="1.5" aria-hidden="true">
            <path d="m3 6 5 5 5-5" />
          </svg>
        )}
      </button>
      {menu}
    </div>
  )
}
