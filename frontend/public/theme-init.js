(() => {
  const root = document.documentElement
  let preference = 'system'

  try {
    const stored = localStorage.getItem('theme')
    if (stored === 'light' || stored === 'dark' || stored === 'system') {
      preference = stored
    }
  } catch {
    // Fall back to the system preference when browser storage is unavailable.
  }

  const systemTheme = window.matchMedia('(prefers-color-scheme: dark)').matches
    ? 'dark'
    : 'light'
  root.dataset.themePreference = preference
  root.dataset.theme = preference === 'system' ? systemTheme : preference
})()
