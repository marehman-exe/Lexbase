// TeamPage.tsx — ui.html enterprise team management
// Allows a Lawyer (firm owner) to add Associates and Paralegals,
// view the current team roster, and deactivate members when needed.

// useState manages the add-member form state and response feedback
import { useState } from 'react'
// React Query hooks for fetching the member list and sending mutations
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query'
// The shared axios instance that authenticates requests with the stored token
import api from '../lib/api'
import DropdownMenu from '../components/DropdownMenu'

// Shape of a team member record returned by the backend list endpoint
interface MemberOut {
  id:        string
  email:     string
  role:      string
  is_active: boolean
}

// Shape of the response when a new team member is successfully created
interface CreateMemberResponse {
  user:             MemberOut
  // Temporary password shown once — the member must change it on first login
  initial_password: string
}

// Maps internal role strings to human-readable labels shown in the UI
const ROLE_LABELS: Record<string, string> = {
  associate: 'Associate',
  paralegal: 'Paralegal',
}

// Maps each role to the background and text colours used in its badge
const ROLE_BADGE: Record<string, { bg: string; color: string }> = {
  associate: { bg: 'var(--color-selected)', color: 'var(--color-accent)' },
  paralegal: { bg: 'var(--color-danger-bg)', color: 'var(--color-danger)' },
}

// Shared Tailwind class string for all text inputs on this page
const inputCls = "w-full rounded-xl border py-3 px-4 text-sm focus:outline-none"
// Shared inline style object for all text inputs on this page
const inputStyle: React.CSSProperties = {
  borderColor: 'var(--color-border)', backgroundColor: 'var(--color-main)', color: 'var(--color-text)',
}

// Main page component for managing the lawyer's firm team
export default function TeamPage() {
  // Get the query client so we can invalidate the team list after mutations
  const qc = useQueryClient()
  // Controlled state for the add-member form inputs
  const [email,   setEmail]   = useState('')
  const [role,    setRole]    = useState('associate')
  // Stores the newly created member's one-time credentials for display
  const [created, setCreated] = useState<CreateMemberResponse | null>(null)
  // Holds an error message string when a mutation fails
  const [error,   setError]   = useState('')

  // Fetch the firm's current team member list from the backend on mount
  const {
    data: members = [],
    isLoading: membersLoading,
    isError: membersError,
  } = useQuery<MemberOut[]>({
    queryKey: ['team'],
    queryFn:  () => api.get('/users/team').then(r => r.data),
  })

  // Mutation for adding a new team member via POST /users/team
  const createMutation = useMutation({
    mutationFn: (body: { email: string; role: string }) =>
      api.post<CreateMemberResponse>('/users/team', body).then(r => r.data),
    onSuccess: (data) => {
      // Display one-time credentials, clear the email field, refresh the list
      setCreated(data); setEmail(''); setError('')
      qc.invalidateQueries({ queryKey: ['team'] })
    },
    onError: (err: unknown) => {
      // Extract the API error detail message if one was returned
      const e = err as { response?: { data?: { detail?: string } } }
      setError(e.response?.data?.detail ?? 'Failed to add member')
    },
  })

  // Mutation for deactivating an active team member via PATCH
  const deactivateMutation = useMutation({
    mutationFn: (id: string) => api.patch(`/users/team/${id}/deactivate`),
    // Refresh the member list so the UI shows the updated inactive status
    onSuccess:  () => qc.invalidateQueries({ queryKey: ['team'] }),
  })

  // Count active and inactive members for the KPI summary row
  const active   = members.filter(m =>  m.is_active).length
  const inactive = members.filter(m => !m.is_active).length

  return (
    <div>
      {/* ── Page header ── */}
      {/* Title and description shown at the top of the team page */}
      <header className="mb-8">
        <h1 className="text-2xl font-semibold" style={{ color: 'var(--color-text)' }}>Team</h1>
        <p className="mt-2 leading-relaxed" style={{ color: 'var(--color-muted)' }}>
          Manage Associates and Paralegals in your firm workspace.
        </p>
      </header>

      {/* KPI row */}
      {/* Three summary stat tiles: total members, active, and inactive counts */}
      <div className="grid grid-cols-3 gap-4 mb-6">
        {[
          { label: 'Total Members', value: membersLoading ? '—' : members.length, sub: 'on your team' },
          { label: 'Active', value: membersLoading ? '—' : active, sub: 'can access now' },
          { label: 'Inactive', value: membersLoading ? '—' : inactive, sub: 'deactivated' },
        ].map(k => (
          <div key={k.label} className="rounded-2xl border bg-white p-5"
               style={{ borderColor: 'var(--color-border)' }}>
            <p className="text-xs font-medium mb-2" style={{ color: 'var(--color-muted)' }}>{k.label}</p>
            <p className="text-2xl font-bold" style={{ color: 'var(--color-text)' }}>{k.value}</p>
            <p className="text-xs mt-1" style={{ color: 'var(--color-muted)' }}>{k.sub}</p>
          </div>
        ))}
      </div>

      {/* Add member form */}
      {/* Card with email input, role selector, and submit button inline */}
      <div className="rounded-2xl border bg-white p-6 mb-6 max-w-xl"
           style={{ borderColor: 'var(--color-border)' }}>
        <h2 className="text-base font-semibold mb-5" style={{ color: 'var(--color-text)' }}>
          Add team member
        </h2>
        {/* Inline row: email field, role dropdown, and Add button side by side */}
        <form
          className="flex flex-col sm:flex-row gap-3"
          onSubmit={event => {
            event.preventDefault()
            createMutation.mutate({ email, role })
          }}
        >
          {/* Email input with gold focus ring on click */}
          <label className="sr-only" htmlFor="team-member-email">Email address</label>
          <input
            id="team-member-email"
            type="email"
            placeholder="Email address"
            required
            value={email}
            onChange={e => setEmail(e.target.value)}
            className={inputCls}
            style={inputStyle}
            onFocus={e => { e.currentTarget.style.boxShadow = '0 0 0 2px color-mix(in srgb, var(--color-accent) 35%, transparent)'; e.currentTarget.style.borderColor = 'var(--color-accent)' }}
            onBlur={e  => { e.currentTarget.style.boxShadow = 'none'; e.currentTarget.style.borderColor = 'var(--color-border)' }}
          />
          {/* Dropdown to select whether the new member is an Associate or Paralegal */}
          <label className="sr-only" htmlFor="team-member-role">Team member role</label>
          <DropdownMenu
            id="team-member-role"
            ariaLabel="Team member role"
            value={role}
            onChange={setRole}
            triggerClassName="min-w-[130px]"
            trigger={null}
            items={[
              { value: 'associate', label: 'Associate' },
              { value: 'paralegal', label: 'Paralegal' },
            ]}
          />
          {/* Submit button — disabled if email is empty or a request is running */}
          <button
            type="submit"
            disabled={!email || createMutation.isPending}
            className="rounded-xl px-5 py-3 text-sm font-bold text-white disabled:opacity-50 transition-colors whitespace-nowrap"
            style={{ backgroundColor: 'var(--color-accent)', color: 'var(--color-accent-foreground)' }}
            onMouseEnter={e => (e.currentTarget as HTMLElement).style.backgroundColor = 'var(--color-accent)'}
            onMouseLeave={e => (e.currentTarget as HTMLElement).style.backgroundColor = 'var(--color-accent)'}
          >
            {createMutation.isPending ? 'Adding…' : 'Add member'}
          </button>
        </form>

        {/* Red error banner shown when the create mutation returns an error */}
        {error && (
          <div className="mt-4 rounded-xl px-4 py-3 text-sm font-semibold"
               role="alert"
               style={{ backgroundColor: 'var(--color-danger-bg)', color: 'var(--color-danger)' }}>
            {error}
          </div>
        )}

        {/* One-time credential banner — only visible immediately after a successful add */}
        {/* The lawyer must copy and share these credentials right away */}
        {created && (
          <div className="mt-4 rounded-xl p-4 border" role="status"
               style={{ backgroundColor: 'var(--color-selected)', borderColor: 'var(--color-border)' }}>
            <p className="text-xs font-bold mb-2" style={{ color: 'var(--color-accent)' }}>
              Share these credentials once — they will not be shown again.
            </p>
            <p className="text-sm" style={{ color: 'var(--color-text)' }}>
              Email: <span className="font-semibold">{created.user.email}</span>
            </p>
            <p className="text-sm font-mono mt-1" style={{ color: 'var(--color-text)' }}>
              Password: {created.initial_password}
            </p>
          </div>
        )}
      </div>

      {/* Members table */}
      {/* Show an empty-state illustration when the team has no members yet */}
      {membersError && (
        <p role="alert" className="mb-4 text-sm" style={{ color: 'var(--color-danger)' }}>
          Team members could not be loaded. Try refreshing the page.
        </p>
      )}
      {deactivateMutation.isError && (
        <p role="alert" className="mb-4 text-sm" style={{ color: 'var(--color-danger)' }}>
          The team member could not be deactivated. Refresh the page and try again.
        </p>
      )}
      {membersLoading && members.length === 0 ? (
        <p role="status" className="py-8 text-center" style={{ color: 'var(--color-muted)' }}>
          Loading team members…
        </p>
      ) : members.length === 0 && !membersError ? (
        <div className="rounded-2xl border border-dashed bg-white p-14 text-center"
             style={{ borderColor: 'var(--color-border)' }}>
          <div className="mx-auto h-14 w-14 rounded-full flex items-center justify-center mb-5"
               style={{ backgroundColor: 'var(--color-selected)', color: 'var(--color-accent)' }}>
            {/* People icon in a green circle for the empty state illustration */}
            <svg width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="currentColor"
                 strokeWidth="1.5" strokeLinecap="round" strokeLinejoin="round">
              <path d="M17 21v-2a4 4 0 0 0-4-4H5a4 4 0 0 0-4 4v2"/>
              <circle cx="9" cy="7" r="4"/>
              <path d="M23 21v-2a4 4 0 0 0-3-3.87M16 3.13a4 4 0 0 1 0 7.75"/>
            </svg>
          </div>
          <h3 className="text-lg font-semibold" style={{ color: 'var(--color-text)' }}>
            No team members yet
          </h3>
          <p className="mt-2 max-w-md mx-auto text-sm leading-6" style={{ color: 'var(--color-muted)' }}>
            Add Associates and Paralegals to give your team access to the knowledge base.
          </p>
        </div>
      ) : (
        // Data table listing every team member with role, status, and deactivate button
        <div className="rounded-2xl border bg-white overflow-hidden"
             style={{ borderColor: 'var(--color-border)' }}>
          <table className="w-full text-sm">
            {/* Table header row with column labels */}
            <thead style={{ backgroundColor: 'var(--color-sidebar)', borderBottom: '1px solid var(--color-border)' }}>
              <tr>
                {['Member', 'Role', 'Status', ''].map(h => (
                  <th key={h} className="px-5 py-3 text-left text-[11px] font-bold uppercase tracking-[.12em]"
                      style={{ color: 'var(--color-muted)' }}>{h}</th>
                ))}
              </tr>
            </thead>
            <tbody>
              {/* One row per team member — hover effect highlights the row */}
              {members.map((m, i) => {
                // Look up the role badge colours, fallback to neutral grey if unknown
                const rb = ROLE_BADGE[m.role] ?? { bg: 'var(--color-selected)', color: 'var(--color-muted)' }
                return (
                  <tr key={m.id}
                      style={{ borderTop: i > 0 ? '1px solid var(--color-border)' : undefined }}
                      onMouseEnter={e => (e.currentTarget as HTMLElement).style.backgroundColor = 'var(--color-sidebar)'}
                      onMouseLeave={e => (e.currentTarget as HTMLElement).style.backgroundColor = ''}>
                    {/* Avatar initials circle and email address in the member column */}
                    <td className="px-5 py-4">
                      <div className="flex items-center gap-3">
                        {/* Avatar circle uses the role badge colour for visual differentiation */}
                        <div className="h-8 w-8 rounded-full flex items-center justify-center text-xs font-bold shrink-0"
                             style={{ backgroundColor: rb.bg, color: rb.color }}>
                          {m.email.slice(0, 2).toUpperCase()}
                        </div>
                        <span className="font-medium" style={{ color: 'var(--color-text)' }}>{m.email}</span>
                      </div>
                    </td>
                    {/* Role badge pill — blue for Associate, red-tinted for Paralegal */}
                    <td className="px-5 py-4">
                      <span className="status-pill rounded-full px-2 py-0.5 text-[11px] font-medium"
                            style={{ color: rb.color }}>
                        {ROLE_LABELS[m.role] ?? m.role}
                      </span>
                    </td>
                    {/* Green "Active" or grey "Inactive" status pill */}
                    <td className="px-5 py-4">
                      <span className="status-pill rounded-full px-2 py-0.5 text-[11px] font-medium"
                            style={m.is_active
                              ? { color: 'var(--color-accent)' }
                              : { color: 'var(--color-muted)' }}>
                        {m.is_active ? 'Active' : 'Inactive'}
                      </span>
                    </td>
                    {/* Deactivate button — only shown for currently active members */}
                    <td className="px-5 py-4 text-right">
                      {m.is_active && (
                        <button
                          onClick={() => {
                            if (!window.confirm(`Deactivate ${m.email}?`)) return
                            deactivateMutation.mutate(m.id)
                          }}
                          className="text-xs font-semibold transition-colors"
                          style={{ color: 'var(--color-muted)' }}
                          onMouseEnter={e => (e.currentTarget as HTMLElement).style.color = 'var(--color-danger)'}
                          onMouseLeave={e => (e.currentTarget as HTMLElement).style.color = 'var(--color-muted)'}
                        >
                          Deactivate
                        </button>
                      )}
                    </td>
                  </tr>
                )
              })}
            </tbody>
          </table>
        </div>
      )}
    </div>
  )
}
