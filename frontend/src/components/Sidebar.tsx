import { useEffect, useRef, useState } from 'react'
import {
  Ellipsis,
  FileText,
  PanelLeftClose,
  PanelLeftOpen,
  Plus,
  Scale,
  Search,
  Settings,
  Users,
  X,
  type LucideIcon,
} from 'lucide-react'
import type { UserRole } from '../types/auth'
import type { ChatSort, ResearchChatSummary } from '../lib/researchChats'
import type { ThemePreference } from '../hooks/useTheme'
import DropdownMenu from './DropdownMenu'

interface NavItem {
  key: string
  label: string
  icon: React.ReactNode
}

interface Props {
  role: UserRole
  active: string
  userName: string
  theme: 'light' | 'dark'
  themePreference: ThemePreference
  collapsed: boolean
  mobileOpen: boolean
  recentChats: ResearchChatSummary[]
  chatsLoading: boolean
  chatsError: boolean
  activeChatId: string | null
  chatSort: ChatSort
  onChatSortChange: (sort: ChatSort) => void
  onNavigate: (key: string) => void
  onNewResearch: () => void
  onOpenChatSearch: () => void
  onOpenChat: (chatId: string) => void
  onRenameChat: (chatId: string, title: string) => Promise<void>
  onToggleChatPin: (chatId: string, pinned: boolean) => void
  onDuplicateChat: (chatId: string) => void
  onExportChat: (chatId: string) => void
  onDeleteChat: (chatId: string) => void
  onToggleCollapsed: () => void
  onThemePreferenceChange: (preference: ThemePreference) => void
  onCloseMobile: () => void
  onSignOut: () => void
}

const icon = (Icon: LucideIcon) => (
  <Icon className="sidebar-icon" size={18} strokeWidth={1.75} aria-hidden="true" />
)

const icons = {
  add: icon(Plus),
  search: icon(Search),
  documents: icon(FileText),
  team: icon(Users),
  settings: icon(Settings),
  brand: icon(Scale),
  lawyers: icon(Users),
  collapse: icon(PanelLeftClose),
  expand: icon(PanelLeftOpen),
  close: icon(X),
}

const ROLE_LABELS: Record<UserRole, string> = {
  super_admin: 'Super Admin',
  lawyer: 'Lawyer',
  associate: 'Associate',
  paralegal: 'Paralegal',
}

interface ChatNode {
  chat: ResearchChatSummary
  children: ChatNode[]
}

function nestChats(chats: ResearchChatSummary[]): ChatNode[] {
  const nodes = new Map(chats.map(chat => [chat.id, { chat, children: [] as ChatNode[] }]))
  const roots: ChatNode[] = []
  for (const chat of chats) {
    const node = nodes.get(chat.id)!
    const parent = chat.parent_chat_id ? nodes.get(chat.parent_chat_id) : undefined
    if (parent && parent !== node) parent.children.push(node)
    else roots.push(node)
  }
  return roots
}

function getNavItems(role: UserRole): NavItem[] {
  if (role === 'super_admin') {
    return [{ key: 'lawyers', label: 'Lawyer Accounts', icon: icons.lawyers }]
  }

  const items: NavItem[] = [
    { key: 'chat-search', label: 'Search', icon: icons.search },
    { key: 'documents', label: 'Documents', icon: icons.documents },
  ]
  if (role === 'lawyer') items.push({ key: 'team', label: 'Team', icon: icons.team })
  return items
}

export default function Sidebar({
  role,
  active,
  userName,
  theme,
  themePreference,
  collapsed,
  mobileOpen,
  recentChats,
  chatsLoading,
  chatsError,
  activeChatId,
  chatSort,
  onChatSortChange,
  onNavigate,
  onNewResearch,
  onOpenChatSearch,
  onOpenChat,
  onRenameChat,
  onToggleChatPin,
  onDuplicateChat,
  onExportChat,
  onDeleteChat,
  onToggleCollapsed,
  onThemePreferenceChange,
  onCloseMobile,
  onSignOut,
}: Props) {
  const [editingChatId, setEditingChatId] = useState<string | null>(null)
  const [editingTitle, setEditingTitle] = useState('')
  const sidebarRef = useRef<HTMLElement>(null)
  const closeButtonRef = useRef<HTMLButtonElement>(null)
  const navItems = getNavItems(role)
  const initials = userName.slice(0, 2).toUpperCase()
  const researcherRole = role !== 'super_admin'
  const chatTree = nestChats(recentChats)

  useEffect(() => {
    if (mobileOpen) closeButtonRef.current?.focus()
  }, [mobileOpen])

  function navigate(key: string) {
    onNavigate(key)
    onCloseMobile()
  }

  function trapMobileFocus(event: React.KeyboardEvent<HTMLElement>) {
    if (!mobileOpen || event.key !== 'Tab') return
    const focusable = Array.from(
      sidebarRef.current?.querySelectorAll<HTMLElement>(
        'button:not([disabled]), a[href], input:not([disabled]), select:not([disabled]), textarea:not([disabled]), summary, [tabindex]:not([tabindex="-1"])',
      ) ?? [],
    ).filter(element => element.getClientRects().length > 0)
    if (!focusable.length) return

    const first = focusable[0]
    const last = focusable[focusable.length - 1]
    if (event.shiftKey && document.activeElement === first) {
      event.preventDefault()
      last.focus()
    } else if (!event.shiftKey && document.activeElement === last) {
      event.preventDefault()
      first.focus()
    }
  }

  return (
    <>
      {mobileOpen && (
        <button
          type="button"
          className="sidebar-backdrop"
          aria-label="Close navigation"
          onClick={onCloseMobile}
        />
      )}
      <aside
        ref={sidebarRef}
        className={`app-sidebar ${collapsed ? 'is-collapsed' : ''} ${mobileOpen ? 'is-mobile-open' : ''}`}
        aria-label="Primary navigation"
        onKeyDown={trapMobileFocus}
      >
        <div className="flex h-14 shrink-0 items-center justify-between border-b px-3"
             style={{ borderColor: 'var(--color-border)' }}>
          <div className="flex min-w-0 items-center gap-2">
            <div className="flex h-8 w-8 shrink-0 items-center justify-center rounded-lg"
                 style={{ backgroundColor: 'var(--color-selected)', color: 'var(--color-accent)' }}>
              {icons.brand}
            </div>
            <span className="sidebar-label truncate text-sm font-semibold">LexBase</span>
          </div>
          <button
            type="button"
            className="hidden h-8 w-8 shrink-0 items-center justify-center rounded-lg md:flex"
            aria-label={collapsed ? 'Expand sidebar' : 'Collapse sidebar'}
            title={collapsed ? 'Expand sidebar' : 'Collapse sidebar'}
            onClick={onToggleCollapsed}
          >
            {collapsed ? icons.expand : icons.collapse}
          </button>
          <button
            type="button"
            ref={closeButtonRef}
            className="flex h-8 w-8 shrink-0 items-center justify-center rounded-lg md:hidden"
            aria-label="Close navigation"
            onClick={onCloseMobile}
          >
            {icons.close}
          </button>
        </div>

        <nav className="flex flex-col gap-1 px-2 py-3" aria-label="Workspace">
          {researcherRole && (
            <button
              type="button"
              className="sidebar-row"
              onClick={() => {
                onNewResearch()
                onCloseMobile()
              }}
              aria-label="New research"
              title="New research"
            >
              {icons.add}
              <span className="sidebar-label">New research</span>
            </button>
          )}
          {navItems.map(item => (
            <button
              key={item.key}
              type="button"
              className="sidebar-row"
              aria-current={item.key === 'chat-search' ? undefined : active === item.key ? 'page' : undefined}
              aria-haspopup={item.key === 'chat-search' ? 'dialog' : undefined}
              aria-label={item.label}
              title={item.label}
              onClick={() => {
                if (item.key === 'chat-search') {
                  onOpenChatSearch()
                  onCloseMobile()
                } else {
                  navigate(item.key)
                }
              }}
            >
              {item.icon}
              <span className="sidebar-label">{item.label}</span>
            </button>
          ))}
          <button
            type="button"
            className="sidebar-row"
            aria-current={active === 'settings' ? 'page' : undefined}
            aria-label="Settings"
            title="Settings"
            onClick={() => navigate('settings')}
          >
            {icons.settings}
            <span className="sidebar-label">Settings</span>
          </button>
        </nav>

        {researcherRole && (
          <section className="sidebar-recent min-h-0 flex-1 overflow-y-auto px-2 pt-3"
                   aria-label="Recent research">
            <div className="flex items-center justify-between gap-2 px-2 pb-2">
              <h2 className="sidebar-section-title whitespace-nowrap text-xs font-medium"
                  style={{ color: 'var(--color-muted)' }}>
                Research chats
              </h2>
              <DropdownMenu
                ariaLabel="Sort research chats"
                value={chatSort}
                onChange={value => {
                  if (value === 'recent' || value === 'newest' || value === 'oldest' || value === 'name') {
                    onChatSortChange(value)
                  }
                }}
                triggerClassName="sidebar-label shrink-0"
                trigger={null}
                items={[
                  { value: 'recent', label: 'Recent activity' },
                  { value: 'newest', label: 'Newest' },
                  { value: 'oldest', label: 'Oldest' },
                  { value: 'name', label: 'Name A-Z' },
                ]}
              />
            </div>
            {chatsLoading ? (
              <p className="sidebar-label px-2 text-xs" role="status" style={{ color: 'var(--color-muted)' }}>
                Loading research chats…
              </p>
            ) : chatsError ? (
              <p className="sidebar-label px-2 text-xs" role="alert" style={{ color: 'var(--color-danger)' }}>
                Research chats could not be loaded.
              </p>
            ) : recentChats.length ? (
              <div className="flex flex-col gap-1">
                {chatTree.map(node => renderChatNode(node))}
              </div>
            ) : (
              <p className="sidebar-label px-2 text-xs" style={{ color: 'var(--color-muted)' }}>
                No saved research chats
              </p>
            )}
          </section>
        )}

        <footer className="shrink-0 border-t p-2" style={{ borderColor: 'var(--color-border)' }}>
          <DropdownMenu
            ariaLabel={`${userName}, ${ROLE_LABELS[role]} account menu`}
            triggerClassName="sidebar-row w-full"
            trigger={
              <>
                <span className="flex h-8 w-8 shrink-0 items-center justify-center rounded-full text-xs font-semibold"
                      style={{ backgroundColor: 'var(--color-selected)' }}>
                  {initials}
                </span>
                <span className="sidebar-label min-w-0 flex-1 text-left">
                  <span className="block truncate text-sm font-medium">{userName}</span>
                  <span className="block text-xs" style={{ color: 'var(--color-muted)' }}>
                    {ROLE_LABELS[role]}
                  </span>
                </span>
              </>
            }
            items={[
              {
                label: `Theme: ${themePreference === 'system' ? `System (${theme})` : themePreference}`,
                onSelect: () => onThemePreferenceChange(
                  themePreference === 'system' ? 'light'
                    : themePreference === 'light' ? 'dark'
                    : 'system',
                ),
              },
              { label: 'Sign out', onSelect: onSignOut },
            ]}
          />
        </footer>
      </aside>
    </>
  )

  function renderChatNode(node: ChatNode, depth = 0): React.ReactNode {
    const { chat } = node
    const isEditing = editingChatId === chat.id
    return (
      <div key={chat.id} className="min-w-0">
        <div className="flex min-w-0 items-center gap-0.5" style={{ paddingLeft: Math.min(depth, 4) * 12 }}>
          {isEditing ? (
            <form
              className="min-w-0 flex-1"
              onSubmit={event => {
                event.preventDefault()
                const title = editingTitle.trim()
                if (!title || title === chat.title) {
                  setEditingChatId(null)
                  return
                }
                void onRenameChat(chat.id, title).then(() => setEditingChatId(null))
              }}
            >
              <input
                autoFocus
                aria-label="Rename chat"
                value={editingTitle}
                maxLength={200}
                onChange={event => setEditingTitle(event.target.value)}
                onKeyDown={event => {
                  if (event.key === 'Escape') setEditingChatId(null)
                }}
                className="w-full rounded border px-2 py-1 text-xs"
              />
            </form>
          ) : (
            <button
              type="button"
              className="sidebar-row min-w-0 flex-1 truncate text-sm"
              aria-current={activeChatId === chat.id ? 'page' : undefined}
              title={chat.title}
              onClick={() => {
                onOpenChat(chat.id)
                onCloseMobile()
              }}
            >
              <span className="sidebar-label block min-w-0 flex-1 truncate">{chat.title}</span>
              {chat.pinned && <span className="sidebar-label text-[10px]" aria-label="Pinned">Pinned</span>}
            </button>
          )}
          <DropdownMenu
            ariaLabel={`Actions for ${chat.title}`}
            triggerClassName="sidebar-label h-7 w-7 justify-center px-0"
            align="end"
            trigger={<Ellipsis size={18} strokeWidth={1.75} aria-hidden="true" />}
            items={[
              { label: 'Rename', onSelect: () => {
                setEditingChatId(chat.id)
                setEditingTitle(chat.title)
              } },
              { label: chat.pinned ? 'Unpin' : 'Pin', onSelect: () => {
                onToggleChatPin(chat.id, !chat.pinned)
              } },
              { label: 'Duplicate', onSelect: () => {
                onDuplicateChat(chat.id)
              } },
              { label: 'Export', onSelect: () => {
                onExportChat(chat.id)
              } },
              { label: 'Delete', danger: true, onSelect: () => {
                  if (window.confirm(`Delete "${chat.title}"? Its branches will be kept.`)) onDeleteChat(chat.id)
              } },
            ]}
          />
        </div>
        {node.children.map(child => renderChatNode(child, depth + 1))}
      </div>
    )
  }
}
