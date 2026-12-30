// DashboardPage.tsx — enterprise application shell with sidebar
// This is the main layout wrapper rendered after a successful login.
// It holds the Sidebar and swaps the right-hand content area based on
// which navigation item the user has clicked.

// useState tracks which page is currently displayed in the content area
import { useCallback, useEffect, useRef, useState } from 'react'
import { Menu } from 'lucide-react'
// useNavigate lets us send the user back to /login after sign-out
import { useNavigate } from 'react-router-dom'
import { useQuery, useQueryClient } from '@tanstack/react-query'
// useAuth provides the current user object and the logout helper
import { useAuth } from '../context/AuthContext'
// The shared axios instance used to call the logout endpoint on the server
import api, { API_BASE_URL } from '../lib/api'
// Sidebar renders the left-hand navigation panel
import Sidebar from '../components/Sidebar'
import ChatSearchDialog from '../components/ChatSearchDialog'
import { useTheme } from '../hooks/useTheme'
import {
  deleteResearchChat,
  duplicateResearchChat,
  exportResearchChat,
  fetchResearchChats,
  researchChatsQueryKey,
  updateResearchChat,
  type ChatSearchResult,
  type ChatSearchTarget,
  type ChatSort,
} from '../lib/researchChats'
// Page shown when the user must set a new password on first login
import ChangePasswordPage from './ChangePasswordPage'
// Inner pages rendered in the main content area based on active navigation
import AdminPage from './AdminPage'
import TeamPage from './TeamPage'
import DocumentsPage from './DocumentsPage'
import MultiTurnResearchPage from './MultiTurnResearchPage'
import SettingsPage from './SettingsPage'

// Determine which page to show first based on the user's role.
// Super admins land on the lawyer management page; everyone else sees research.
function defaultPage(role: string): string {
  if (role === 'super_admin') return 'lawyers'
  return 'research'
}

// Main authenticated shell — renders sidebar + active inner page
export default function DashboardPage() {
  // Destructure user info and auth helpers from the auth context
  const { user, login, logout } = useAuth()
  const navigate  = useNavigate()
  const queryClient = useQueryClient()
  const { theme, preference: themePreference, setPreference: setThemePreference } = useTheme()
  // Track which section key is currently active in the sidebar
  const [page, setPage] = useState(() => defaultPage(user?.role ?? ''))
  const [collapsed, setCollapsed] = useState(false)
  const [mobileOpen, setMobileOpen] = useState(false)
  const [researchResetKey, setResearchResetKey] = useState(0)
  const [activeChatId, setActiveChatId] = useState<string | null>(null)
  const [chatSort, setChatSort] = useState<ChatSort>('recent')
  const [chatActionError, setChatActionError] = useState<string | null>(null)
  const [chatSearchOpen, setChatSearchOpen] = useState(false)
  const [searchTarget, setSearchTarget] = useState<ChatSearchTarget | null>(null)
  const searchRequestId = useRef(0)
  const mobileMenuButton = useRef<HTMLButtonElement>(null)
  const closeMobileSidebar = useCallback(() => {
    setMobileOpen(false)
    if (window.matchMedia('(max-width: 767px)').matches) {
      window.requestAnimationFrame(() => mobileMenuButton.current?.focus())
    }
  }, [])
  const handleSearchTargetHandled = useCallback((requestId: number) => {
    setSearchTarget(current => current?.requestId === requestId ? null : current)
  }, [])
  const {
    data: recentChats = [],
    isLoading: chatsLoading,
    isError: chatsError,
  } = useQuery({
    queryKey: researchChatsQueryKey(user?.userId, chatSort),
    queryFn: () => fetchResearchChats(chatSort),
    staleTime: 30_000,
    enabled: Boolean(user?.userId && user.role !== 'super_admin'),
  })

  useEffect(() => {
    if (!mobileOpen) return
    const handleEscape = (event: KeyboardEvent) => {
      if (event.key === 'Escape') closeMobileSidebar()
    }
    window.addEventListener('keydown', handleEscape)
    return () => window.removeEventListener('keydown', handleEscape)
  }, [mobileOpen, closeMobileSidebar])

  // Force password change on first login
  // If mustChangePw is true the user cannot access any other page yet
  if (user?.mustChangePw) {
    return (
      // Render the change-password screen instead of the normal dashboard
      <ChangePasswordPage
        onDone={async () => {
          // Refresh the token pair so we never hand a stale/expired access token
          // back into login() — an expired token makes decodeUser return null,
          // which clears the user and causes an immediate redirect to /login.
          const storedRefresh = localStorage.getItem('refresh_token') ?? ''
          try {
            const res = await fetch(
              `${API_BASE_URL}/auth/refresh`,
              {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({ refresh_token: storedRefresh }),
              },
            )
            if (res.ok) {
              const data = await res.json()
              login(data.access_token, data.refresh_token, false)
              return
            }
          } catch { /* fall through to localStorage path */ }
          // Fallback: use the stored token as-is (still works within the 15-min window)
          const token = localStorage.getItem('access_token') ?? ''
          login(token, storedRefresh, false)
        }}
      />
    )
  }

  // Calls the server logout endpoint to invalidate the refresh token,
  // then clears local state and redirects the user to the login page
  async function handleSignOut() {
    const refreshToken = localStorage.getItem('refresh_token')
    if (refreshToken) {
      // Fire-and-forget — we log out locally even if the server call fails
      await api.post('/auth/logout', { refresh_token: refreshToken }).catch(() => {})
    }
    logout()
    navigate('/login')
  }

  // Derive a display name from userId (we only have the ID in the token)
  // We take the first 8 characters so the sidebar doesn't overflow
  const displayName = user?.userId?.slice(0, 8) ?? 'User'

  function navigateToPage(nextPage: string) {
    setPage(nextPage)
    setMobileOpen(false)
  }

  function startNewResearch() {
    setPage('research')
    setActiveChatId(null)
    setSearchTarget(null)
    setResearchResetKey(key => key + 1)
    setMobileOpen(false)
  }

  function openResearchChat(chatId: string) {
    setPage('research')
    setActiveChatId(chatId)
    setSearchTarget(null)
  }

  function openSearchResult(result: ChatSearchResult, query: string) {
    setChatSearchOpen(false)
    setPage('research')
    setActiveChatId(result.chat_id)
    setSearchTarget({
      requestId: ++searchRequestId.current,
      chatId: result.chat_id,
      messageId: result.message_id,
      passageId: result.passage_id,
      matchType: result.match_type,
      query,
    })
    setMobileOpen(false)
  }

  function openChatSearch() {
    setChatSearchOpen(true)
    setMobileOpen(false)
  }

  async function runChatAction(action: () => Promise<unknown>) {
    setChatActionError(null)
    try {
      await action()
      await queryClient.invalidateQueries({
        queryKey: researchChatsQueryKey(user?.userId),
      })
    } catch {
      setChatActionError('The research chat action failed. Please try again.')
    }
  }

  async function renameChat(chatId: string, title: string) {
    await runChatAction(() => updateResearchChat(chatId, { title }))
  }

  function toggleChatPin(chatId: string, pinned: boolean) {
    void runChatAction(() => updateResearchChat(chatId, { pinned }))
  }

  function duplicateChat(chatId: string) {
    void runChatAction(async () => {
      const duplicate = await duplicateResearchChat(chatId)
      setPage('research')
      setActiveChatId(duplicate.chat.id)
    })
  }

  function exportChat(chatId: string) {
    void runChatAction(async () => {
      const blob = await exportResearchChat(chatId)
      const objectUrl = URL.createObjectURL(blob)
      const link = document.createElement('a')
      link.href = objectUrl
      link.download = `lexbase-research-${chatId}.md`
      document.body.appendChild(link)
      link.click()
      link.remove()
      URL.revokeObjectURL(objectUrl)
    })
  }

  function removeChat(chatId: string) {
    void runChatAction(async () => {
      await deleteResearchChat(chatId)
      if (activeChatId === chatId) {
        setActiveChatId(null)
        setSearchTarget(null)
        setResearchResetKey(key => key + 1)
      }
    })
  }

  return (
    <div className="app-shell flex h-dvh min-h-0 overflow-hidden">
      <Sidebar
        role={user!.role}
        active={page}
        onNavigate={navigateToPage}
        userName={displayName}
        theme={theme}
        themePreference={themePreference}
        collapsed={collapsed}
        mobileOpen={mobileOpen}
        recentChats={recentChats}
        chatsLoading={chatsLoading}
        chatsError={chatsError}
        activeChatId={activeChatId}
        chatSort={chatSort}
        onChatSortChange={setChatSort}
        onNewResearch={startNewResearch}
        onOpenChatSearch={openChatSearch}
        onOpenChat={openResearchChat}
        onRenameChat={renameChat}
        onToggleChatPin={toggleChatPin}
        onDuplicateChat={duplicateChat}
        onExportChat={exportChat}
        onDeleteChat={removeChat}
        onToggleCollapsed={() => setCollapsed(value => !value)}
        onThemePreferenceChange={setThemePreference}
        onCloseMobile={closeMobileSidebar}
        onSignOut={handleSignOut}
      />

      <div className="app-content">
        <header className="mobile-app-header">
          <button
            type="button"
            ref={mobileMenuButton}
            className="flex h-8 w-8 items-center justify-center rounded-lg"
            aria-label="Open navigation"
            aria-expanded={mobileOpen}
            onClick={() => setMobileOpen(true)}
          >
            <Menu size={18} strokeWidth={1.75} aria-hidden="true" />
          </button>
          <span className="text-sm font-semibold">LexBase</span>
        </header>

        <main className={`dashboard-main ${page === 'research' ? 'research-main' : ''}`}>
          {page === 'research' ? (
            <MultiTurnResearchPage
              key={`${researchResetKey}:${activeChatId ?? 'new'}`}
              activeChatId={activeChatId}
              onActiveChatChange={setActiveChatId}
              searchTarget={searchTarget?.chatId === activeChatId ? searchTarget : null}
              onSearchTargetHandled={handleSearchTargetHandled}
            />
          ) : (
            <div className="page-container">
              {page === 'lawyers' && <AdminPage />}
              {page === 'documents' && <DocumentsPage />}
              {page === 'team' && <TeamPage />}
              {page === 'settings' && (
                <SettingsPage
                  onPasswordChanged={() => setPage(defaultPage(user?.role ?? ''))}
                  themePreference={themePreference}
                  onThemePreferenceChange={setThemePreference}
                />
              )}
            </div>
          )}
          {chatActionError && (
            <p className="fixed bottom-4 right-4 z-50 rounded-lg border px-4 py-3 text-sm"
               role="alert"
               style={{ borderColor: 'var(--color-danger)', background: 'var(--color-main)', color: 'var(--color-danger)' }}>
              {chatActionError}
            </p>
          )}
        </main>
      </div>
      <ChatSearchDialog
        open={chatSearchOpen}
        onClose={() => setChatSearchOpen(false)}
        onSelectResult={openSearchResult}
      />
    </div>
  )
}
