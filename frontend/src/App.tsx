import { useEffect, useRef, useState, type FormEvent } from 'react'
import Dashboard from './Dashboard'
import DeviceConnectionForm from './DeviceConnectionForm'
import Discovery from './Discovery'
import PollingControls from './PollingControls'
import { formatDeviceTime, type DeviceForm, type ManagedDevice } from './devices'
import './App.css'

type User = { id: number; username: string; role: 'admin' | 'viewer'; has_password: boolean }
type LocalUser = User & { is_active: boolean }
type AuthStatus = 'loading' | 'ready' | 'unauthenticated' | 'error'
type OidcStatus = { enabled: boolean; linked: boolean }
type OidcSettings = { source: 'none' | 'database' | 'environment'; issuer?: string; client_id?: string; redirect_uri?: string }
type ProxySettings = { source: 'database' | 'environment'; configured: string[]; active: string[] }
type DeviceAuditEvent = {
  id: number
  device_name: string
  actor_name: string
  action: string
  outcome: string
  details: string
  created_at: string
}
const emptyDeviceForm: DeviceForm = {
  id: null, name: '', host: '', port: '161', kind: 'pdu', model: '', snmp_version: 'v2c', community: '',
}

async function loadManagedDevices(signal?: AbortSignal): Promise<ManagedDevice[]> {
  const response = await fetch('/api/devices', { signal })
  if (!response.ok) throw new Error('Unable to load managed devices')
  return response.json() as Promise<ManagedDevice[]>
}

async function loadDeviceAudit(signal?: AbortSignal): Promise<DeviceAuditEvent[]> {
  const response = await fetch('/api/devices/audit', { signal })
  if (!response.ok) throw new Error('Unable to load device audit history')
  return response.json() as Promise<DeviceAuditEvent[]>
}

function App() {
  const refreshSequence = useRef(0)
  const [managedDevices, setManagedDevices] = useState<ManagedDevice[]>([])
  const [deviceStatus, setDeviceStatus] = useState<'loading' | 'ready' | 'error'>('loading')
  const [pollerRunning, setPollerRunning] = useState(false)
  const [pollingBusy, setPollingBusy] = useState<number | null>(null)
  const [deviceEvents, setDeviceEvents] = useState<DeviceAuditEvent[]>([])
  const [deviceForm, setDeviceForm] = useState<DeviceForm>(emptyDeviceForm)
  const [adopting, setAdopting] = useState(false)
  const [deviceSaving, setDeviceSaving] = useState(false)
  const [adoptionMessage, setAdoptionMessage] = useState('')
  const [adoptionError, setAdoptionError] = useState('')
  const [deviceMessage, setDeviceMessage] = useState('')
  const [deviceError, setDeviceError] = useState('')
  const [authStatus, setAuthStatus] = useState<AuthStatus>('loading')
  const [authError, setAuthError] = useState('')
  const [oidc, setOidc] = useState<OidcStatus>({ enabled: false, linked: false })
  const [oidcError, setOidcError] = useState('')
  const [oidcSettings, setOidcSettings] = useState<OidcSettings | null>(null)
  const [oidcIssuer, setOidcIssuer] = useState('')
  const [oidcClientId, setOidcClientId] = useState('')
  const [oidcSecret, setOidcSecret] = useState('')
  const [oidcRedirect, setOidcRedirect] = useState('')
  const [oidcSettingsMessage, setOidcSettingsMessage] = useState('')
  const [proxySettings, setProxySettings] = useState<ProxySettings | null>(null)
  const [trustedProxies, setTrustedProxies] = useState('')
  const [proxyMessage, setProxyMessage] = useState('')
  const [settings, setSettings] = useState(window.location.hash.startsWith('#settings'))
  const [csrfToken, setCsrfToken] = useState('')
  const [user, setUser] = useState<User | null>(null)
  const [users, setUsers] = useState<LocalUser[]>([])
  const [userError, setUserError] = useState('')
  const [passwordError, setPasswordError] = useState('')
  const [newUsername, setNewUsername] = useState('')
  const [newPassword, setNewPassword] = useState('')
  const [resetUserId, setResetUserId] = useState('')
  const [resetPassword, setResetPassword] = useState('')
  const [resetMessage, setResetMessage] = useState('')
  const [currentPassword, setCurrentPassword] = useState('')
  const [updatedPassword, setUpdatedPassword] = useState('')
  const [username, setUsername] = useState('')
  const [password, setPassword] = useState('')
  const [dark, setDark] = useState(false)
  const [collapsed, setCollapsed] = useState(false)

  async function loadUsers(token: string) {
    const response = await fetch('/api/auth/users')
    if (!response.ok) throw new Error('Unable to load local accounts')
    setUsers((await response.json()) as LocalUser[])
    setCsrfToken(token)
  }

  async function loadOidcSettings(signal?: AbortSignal) {
    const response = await fetch('/api/auth/oidc/settings', { signal })
    if (!response.ok) throw new Error('Unable to load OIDC settings')
    const result = (await response.json()) as OidcSettings
    setOidcSettings(result)
    setOidcIssuer(result.issuer ?? '')
    setOidcClientId(result.client_id ?? '')
    setOidcRedirect(result.redirect_uri ?? '')
  }

  async function loadProxySettings(signal?: AbortSignal) {
    const response = await fetch('/api/settings/proxy', { signal })
    if (!response.ok) throw new Error('Unable to load proxy settings')
    const result = (await response.json()) as ProxySettings
    setProxySettings(result)
    setTrustedProxies(result.configured.join(', '))
  }

  async function refreshManagedDevices(signal?: AbortSignal) {
    const sequence = ++refreshSequence.current
    try {
      const [currentDevices, events, pollerResponse] = await Promise.all([
        loadManagedDevices(signal),
        loadDeviceAudit(signal),
        fetch('/api/devices/polling/status', { signal }),
      ])
      if (!pollerResponse.ok) throw new Error('Unable to load polling status')
      const poller = (await pollerResponse.json()) as { running: boolean }
      if (signal?.aborted || sequence !== refreshSequence.current) return
      setManagedDevices(currentDevices)
      setDeviceEvents(events)
      setPollerRunning(poller.running)
      setDeviceStatus('ready')
    } catch (error) {
      if (signal?.aborted || sequence !== refreshSequence.current) return
      setDeviceStatus('error')
      throw error
    }
  }

  useEffect(() => {
    function onHashChange() {
      setSettings(window.location.hash.startsWith('#settings'))
    }
    window.addEventListener('hashchange', onHashChange)
    return () => window.removeEventListener('hashchange', onHashChange)
  }, [])

  useEffect(() => {
    const controller = new AbortController()
    async function initialize() {
      try {
        const csrfResponse = await fetch('/api/auth/csrf', { signal: controller.signal })
        if (!csrfResponse.ok) throw new Error('Unable to initialize authentication')
        const csrf = (await csrfResponse.json()) as { csrf_token: string }
        setCsrfToken(csrf.csrf_token)
        const oidcResponse = await fetch('/api/auth/oidc/status', { signal: controller.signal })
        if (oidcResponse.ok) setOidc((await oidcResponse.json()) as OidcStatus)
        else setOidcError('OIDC is unavailable. Local sign-in remains available.')

        const meResponse = await fetch('/api/auth/me', { signal: controller.signal })
        if (meResponse.status === 401) {
          setAuthStatus('unauthenticated')
          return
        }
        if (!meResponse.ok) throw new Error('Unable to verify the current session')

        const currentUser = (await meResponse.json()) as User
        setUser(currentUser)
        if (currentUser.role === 'admin') {
          const usersResponse = await fetch('/api/auth/users', { signal: controller.signal })
          if (!usersResponse.ok) throw new Error('Unable to load local accounts')
          setUsers((await usersResponse.json()) as LocalUser[])
          await loadOidcSettings(controller.signal)
          await loadProxySettings(controller.signal)
          await refreshManagedDevices(controller.signal)
        }
        setAuthStatus('ready')
      } catch {
        if (!controller.signal.aborted) {
          setAuthStatus('error')
        }
      }
    }
    void initialize()
    return () => controller.abort()
  }, [])

  useEffect(() => {
    if (authStatus !== 'ready' || user?.role !== 'admin') return
    const controller = new AbortController()
    const timer = window.setInterval(() => {
      void refreshManagedDevices(controller.signal).catch(() => {
        if (!controller.signal.aborted) setDeviceStatus('error')
      })
    }, 10000)
    return () => {
      controller.abort()
      window.clearInterval(timer)
    }
  }, [authStatus, user?.role])

  async function handleLogin(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    setAuthError('')
    try {
      const response = await fetch('/api/auth/login', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json', 'X-CSRF-Token': csrfToken },
        body: JSON.stringify({ username, password }),
      })
      if (response.status === 429) {
        setAuthError('Too many sign-in attempts. Wait a minute before trying again.')
        return
      }
      if (!response.ok) {
        setAuthError(response.status === 401 ? 'Invalid username or password.' : 'Unable to sign in.')
        return
      }

      const result = (await response.json()) as { user: User; csrf_token: string }
      setCsrfToken(result.csrf_token)
      setUser(result.user)
      const oidcResponse = await fetch('/api/auth/oidc/status')
      if (oidcResponse.ok) setOidc((await oidcResponse.json()) as OidcStatus)
      else setOidcError('OIDC is unavailable. Check the provider configuration.')
      setPassword('')
      setAuthStatus('ready')
      if (result.user.role === 'admin') {
        await loadUsers(result.csrf_token)
        await loadOidcSettings()
        await loadProxySettings()
        await refreshManagedDevices()
      }
      setAuthStatus('ready')
    } catch {
      setAuthError('Unable to contact the RackFuse API.')
    }
  }

  async function handleLogout() {
    setAuthError('')
    try {
      const response = await fetch('/api/auth/logout', {
        method: 'POST',
        headers: { 'X-CSRF-Token': csrfToken },
      })
      if (!response.ok) throw new Error('Unable to sign out')
      refreshSequence.current += 1
      setUser(null)
      setManagedDevices([])
      setDeviceStatus('loading')
      setPollerRunning(false)
      setPollingBusy(null)
      setDeviceEvents([])
      setDeviceForm(emptyDeviceForm)
      setAdopting(false)
      setDeviceSaving(false)
      setAdoptionMessage('')
      setAdoptionError('')
      setDeviceMessage('')
      setDeviceError('')
      setUsers([])
      setOidcSettings(null)
      setProxySettings(null)
      setTrustedProxies('')
      setProxyMessage('')
      setOidcSecret('')
      setResetPassword('')
      setNewPassword('')
      setCurrentPassword('')
      setUpdatedPassword('')
      setAuthStatus('unauthenticated')
      const csrfResponse = await fetch('/api/auth/csrf')
      if (csrfResponse.ok) {
        const result = (await csrfResponse.json()) as { csrf_token: string }
        setCsrfToken(result.csrf_token)
      }
    } catch {
      setAuthError('Unable to sign out. Check that the API is available and try again.')
    }
  }

  async function handleCreateUser(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    setUserError('')
    try {
      const response = await fetch('/api/auth/users', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json', 'X-CSRF-Token': csrfToken },
        body: JSON.stringify({ username: newUsername, password: newPassword }),
      })
      if (response.status === 409) {
        setUserError('That username already exists.')
        return
      }
      if (!response.ok) {
        setUserError('Unable to create the account. Check the username and password requirements.')
        return
      }
      setNewUsername('')
      setNewPassword('')
      await loadUsers(csrfToken)
    } catch {
      setUserError('Unable to contact the RackFuse API.')
    }
  }

  async function handlePasswordChange(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    setPasswordError('')
    try {
      const response = await fetch('/api/auth/password', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json', 'X-CSRF-Token': csrfToken },
        body: JSON.stringify({
          current_password: currentPassword,
          new_password: updatedPassword,
        }),
      })
      if (response.status === 403) {
        setPasswordError('Current password is incorrect.')
        return
      }
      if (!response.ok) {
        setPasswordError('Unable to change the password. Use at least 12 characters.')
        return
      }
      const result = (await response.json()) as { csrf_token: string }
      setCsrfToken(result.csrf_token)
      setCurrentPassword('')
      setUpdatedPassword('')
      setPasswordError('Password updated. Other active sessions have been signed out.')
    } catch {
      setPasswordError('Unable to contact the RackFuse API.')
    }
  }

  async function handleResetPassword(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    setResetMessage('')
    const account = users.find((item) => String(item.id) === resetUserId)
    if (!account || !window.confirm(`Reset the password for ${account.username} and sign out all their sessions?`)) return
    try {
      const response = await fetch(`/api/auth/users/${account.id}/password`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json', 'X-CSRF-Token': csrfToken },
        body: JSON.stringify({ new_password: resetPassword }),
      })
      if (!response.ok) throw new Error('Unable to reset password')
      setResetPassword('')
      setResetMessage('Password reset. The account’s sessions have been signed out.')
    } catch {
      setResetMessage('Unable to reset the password. Check the account and password requirements.')
    }
  }

  async function saveOidcSettings(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    setOidcSettingsMessage('')
    if (!window.confirm('Save this provider? Changing it may prevent OIDC-only accounts from signing in.')) return
    try {
      const response = await fetch('/api/auth/oidc/settings', {
        method: 'PUT',
        headers: { 'Content-Type': 'application/json', 'X-CSRF-Token': csrfToken },
        body: JSON.stringify({ issuer: oidcIssuer, client_id: oidcClientId, client_secret: oidcSecret, redirect_uri: oidcRedirect }),
      })
      if (!response.ok) throw new Error('Unable to save settings')
      setOidcSecret('')
      await loadOidcSettings()
      const status = await fetch('/api/auth/oidc/status')
      if (!status.ok) throw new Error('Unable to load OIDC status')
      setOidc((await status.json()) as OidcStatus)
      setOidcError('')
      setOidcSettingsMessage('OIDC settings saved.')
    } catch {
      setOidcSettingsMessage('Unable to save OIDC settings. Check the values and server encryption key.')
    }
  }

  async function saveProxySettings(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    setProxyMessage('')
    if (!window.confirm('Only trust proxy IPs you control. Incorrect settings can allow clients to spoof their address. Save these settings?')) return
    try {
      const response = await fetch('/api/settings/proxy', {
        method: 'PUT',
        headers: { 'Content-Type': 'application/json', 'X-CSRF-Token': csrfToken },
        body: JSON.stringify({ trusted_proxies: trustedProxies }),
      })
      if (!response.ok) throw new Error('Unable to save proxy settings')
      await loadProxySettings()
      setProxyMessage('Saved. Restart the backend to apply these settings.')
    } catch {
      setProxyMessage('Unable to save proxy settings. Enter comma-separated IP addresses and check the server configuration.')
    }
  }

  function confirmDiscardAdoption() {
    const hasChanges = adopting && (
      deviceForm.name !== '' || deviceForm.model !== '' ||
      deviceForm.community !== '' || deviceForm.kind !== 'pdu'
    )
    return !hasChanges || window.confirm('Discard the device details you entered?')
  }

  async function saveDevice(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const editing = deviceForm.id !== null
    const setMessage = editing ? setDeviceMessage : setAdoptionMessage
    const setError = editing ? setDeviceError : setAdoptionError
    setMessage('')
    setError('')
    const body = {
      name: deviceForm.name,
      host: deviceForm.host,
      port: Number(deviceForm.port),
      kind: deviceForm.kind,
      model: deviceForm.model || null,
      snmp_version: deviceForm.snmp_version,
      ...(deviceForm.community ? { community: deviceForm.community } : {}),
    }
    let saved = false
    setDeviceSaving(true)
    try {
      const response = await fetch(deviceForm.id ? `/api/devices/${deviceForm.id}` : '/api/devices', {
        method: deviceForm.id ? 'PATCH' : 'POST',
        headers: { 'Content-Type': 'application/json', 'X-CSRF-Token': csrfToken },
        body: JSON.stringify(body),
      })
      if (response.status === 409) {
        setError('A device is already configured at that host and port.')
        return
      }
      if (response.status === 503) {
        setError('Device credential encryption is unavailable. Configure DEVICE_ENCRYPTION_KEY and restart the backend.')
        return
      }
      if (!response.ok) throw new Error('Unable to save device')
      saved = true
      setDeviceForm(emptyDeviceForm)
      setAdopting(false)
      setMessage('Device settings saved. Polling is disabled; test the connection explicitly to verify SNMP access.')
      await refreshManagedDevices()
    } catch {
      setError(saved
        ? 'Device saved, but inventory could not be refreshed. Retry loading the inventory.'
        : 'Unable to save device settings. Check the values and backend configuration.')
    } finally {
      setDeviceSaving(false)
    }
  }

  async function testDevice(id: number) {
    const device = managedDevices.find((item) => item.id === id)
    if (!device || !window.confirm(
      `Send one read-only SNMP identity request to ${device.host}:${device.port}? ` +
      'SNMPv1/v2c credentials are sent without encryption. No device settings will be changed.',
    )) return
    setDeviceMessage('')
    setDeviceError('')
    try {
      const response = await fetch(`/api/devices/${id}/test`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json', 'X-CSRF-Token': csrfToken },
        body: JSON.stringify({ confirmed: true }),
      })
      if (response.status === 409) {
        setDeviceError('Device settings or results changed during the test. Refresh and try again.')
        await refreshManagedDevices()
        return
      }
      if (!response.ok) throw new Error('Unable to test device connection')
      const result = (await response.json()) as { success: boolean; message: string }
      setDeviceMessage(`${device.name}: ${result.message}`)
      await refreshManagedDevices()
    } catch {
      setDeviceError('Unable to test the connection. Check the endpoint, SNMP settings, and encryption key.')
    }
  }

  async function configurePolling(device: ManagedDevice, enabled: boolean, interval: number, measurements: boolean) {
    if (!window.confirm(
      enabled
        ? `Enable read-only identity polling${measurements ? ' and standard measurements' : ' only'} for ${device.name} every ${interval} seconds? SNMPv1/v2c sends the community string without encryption.`
        : `Disable polling and measurements for ${device.name}? An in-flight request may still complete.`,
    )) return
    setDeviceError('')
    setDeviceMessage('')
    setPollingBusy(device.id)
    try {
      const response = await fetch(`/api/devices/${device.id}/polling`, {
        method: 'PUT',
        headers: { 'Content-Type': 'application/json', 'X-CSRF-Token': csrfToken },
        body: JSON.stringify({ enabled, interval_seconds: interval, measurements_enabled: measurements, confirmed: true }),
      })
      if (!response.ok) throw new Error('Unable to change polling')
      await refreshManagedDevices()
      setDeviceMessage(enabled ? `Identity polling enabled; measurements ${measurements ? 'enabled' : 'disabled'}.` : 'Polling disabled.')
    } catch {
      setDeviceError('Unable to change polling settings. Check that the polling worker is running and the device encryption key is configured.')
    } finally {
      setPollingBusy(null)
    }
  }

  async function deleteDevice(id: number) {
    const device = managedDevices.find((item) => item.id === id)
    if (!device || !window.confirm(`Remove the saved connection for ${device.name}? This does not change the device.`)) return
    setDeviceMessage('')
    setDeviceError('')
    try {
      const response = await fetch(`/api/devices/${id}`, {
        method: 'DELETE',
        headers: { 'X-CSRF-Token': csrfToken },
      })
      if (!response.ok) throw new Error('Unable to remove device')
      setDeviceMessage('Saved device connection removed.')
      if (deviceForm.id === id) setDeviceForm(emptyDeviceForm)
      await refreshManagedDevices()
    } catch {
      setDeviceError('Unable to remove the saved device connection.')
    }
  }

  async function disableOidc() {
    setOidcSettingsMessage('')
    if (!window.confirm('Disable OIDC? OIDC-only accounts will be unable to sign in until this provider is restored.')) return
    try {
      const response = await fetch('/api/auth/oidc/settings', {
        method: 'DELETE', headers: { 'X-CSRF-Token': csrfToken },
      })
      if (!response.ok) throw new Error('Unable to disable OIDC')
      setOidcSecret('')
      await loadOidcSettings()
      setOidc({ enabled: false, linked: false })
      setOidcError('')
      setOidcSettingsMessage('OIDC disabled.')
    } catch {
      setOidcSettingsMessage('Unable to disable OIDC.')
    }
  }

  async function startOidc(link: boolean) {
    setOidcError('')
    try {
      const response = await fetch(`/api/auth/oidc/start${link ? '?link=true' : ''}`, {
        method: 'POST',
        headers: { 'X-CSRF-Token': csrfToken },
      })
      if (!response.ok) throw new Error('Unable to start OIDC authentication')
      const result = (await response.json()) as { authorization_url: string }
      window.location.assign(result.authorization_url)
    } catch {
      setOidcError('Unable to start OIDC authentication. Check the provider configuration.')
    }
  }

  async function unlinkOidc() {
    setOidcError('')
    try {
      const response = await fetch('/api/auth/oidc/link', {
        method: 'DELETE',
        headers: { 'X-CSRF-Token': csrfToken },
      })
      if (!response.ok) throw new Error('Unable to disconnect identity')
      setOidc({ ...oidc, linked: false })
    } catch {
      setOidcError('Unable to disconnect the identity. Check your sign-in methods.')
    }
  }

  if (authStatus === 'loading') {
    return <main className="auth-page"><p role="status">Loading RackFuse…</p></main>
  }

  if (authStatus === 'error') {
    return (
      <main className="auth-page">
        <section className="auth-card">
          <div className="brand"><img className="brand-mark" src="/app-icon.svg" alt="" /><strong>RackFuse</strong></div>
          <p role="alert">Unable to connect to the RackFuse API. Check that the API is running.</p>
          <button onClick={() => window.location.reload()}>Retry</button>
        </section>
      </main>
    )
  }

  if (authStatus === 'unauthenticated' || !user) {
    return (
      <main className="auth-page">
        <section className="auth-card">
          <div className="brand"><img className="brand-mark" src="/app-icon.svg" alt="" /><strong>RackFuse</strong></div>
          <h1>Sign in</h1>
          <p>Use your local RackFuse account.</p>
          <form onSubmit={handleLogin}>
            <label htmlFor="login-username">Username</label>
            <input id="login-username" autoComplete="username" required value={username}
              onChange={(event) => setUsername(event.target.value)} />
            <label htmlFor="login-password">Password</label>
            <input id="login-password" type="password" autoComplete="current-password" required
              maxLength={128} value={password} onChange={(event) => setPassword(event.target.value)} />
            <button type="submit">Sign in</button>
          </form>
          {oidc.enabled && <button type="button" onClick={() => void startOidc(false)}>Sign in with OIDC</button>}
          {oidcError && <p className="form-error" role="alert">{oidcError}</p>}
          {authError && <p className="form-error" role="alert">{authError}</p>}
          <p className="setup-help">Create the first administrator with <code>python -m app.auth.cli create-admin</code> from the backend directory.</p>
        </section>
      </main>
    )
  }

  return (
    <div className={`app ${dark ? 'dark' : ''} ${collapsed ? 'collapsed' : ''}`}>
      <aside className="sidebar">
        <div className="brand"><img className="brand-mark" src="/app-icon.svg" alt="" /><strong>RackFuse</strong></div>
        <button className="nav-toggle" onClick={() => setCollapsed(!collapsed)} aria-expanded={!collapsed}>
          {collapsed ? 'Show navigation' : 'Hide navigation'}
        </button>
        {!collapsed && <nav aria-label="Main navigation">
          <a className={!settings ? 'nav-active' : ''} href="#overview">Overview</a>
          <a href="#inventory">Device inventory</a>
          {user.role === 'admin' && <a href="#discovery">Discover devices</a>}
          {user.role === 'admin' && <a href="#managed-devices">Connected devices</a>}
          <a className={settings ? 'nav-active' : ''} href="#settings">Settings</a>
        </nav>}
        <p className="sidebar-footer">Development preview<br />Read-only SNMP checks</p>
      </aside>
      <main id="overview">
        <header className="topbar">
          <span>RackFuse / {settings ? 'Settings' : 'Overview'} · {user.username} ({user.role})</span>
          <div className="topbar-actions">
            <button onClick={() => setDark(!dark)}>{dark ? 'Light theme' : 'Dark theme'}</button>
            <button onClick={() => void handleLogout()}>Sign out</button>
          </div>
        </header>
        <div className="content">
          {!settings && <>
          {authError && <p className="form-error" role="alert">{authError}</p>}
          {user.role === 'admin' && deviceStatus === 'ready' && !pollerRunning &&
            <p className="form-error" role="alert">Identity polling has stopped. Restart the backend and check its logs.</p>}
          <Dashboard isAdmin={user.role === 'admin'} devices={managedDevices} deviceStatus={deviceStatus}
            onRetry={() => {
              setDeviceError('')
              void refreshManagedDevices().catch(() => setDeviceStatus('error'))
            }} />
          {user.role === 'admin' && <Discovery csrfToken={csrfToken} disabled={deviceSaving} onStart={() => {
            if (!confirmDiscardAdoption()) return false
            if (adopting) setDeviceForm(emptyDeviceForm)
            setAdopting(false)
            setAdoptionMessage('')
            setAdoptionError('')
            return true
          }} onSelect={(host, port, snmp_version) => {
            if (!confirmDiscardAdoption()) return
            if (deviceForm.id !== null && !window.confirm('Discard the current device edits?')) return
            setDeviceForm({ ...emptyDeviceForm, host, port: String(port), snmp_version })
            setAdopting(true)
            setDeviceError('')
            setDeviceMessage('')
            setAdoptionError('')
            setAdoptionMessage('')
          }}>
            {adopting && <DeviceConnectionForm key={`${deviceForm.host}:${deviceForm.port}-${deviceForm.snmp_version}`}
              form={deviceForm} busy={deviceSaving} onChange={setDeviceForm}
              onSubmit={saveDevice} onCancel={() => {
                setDeviceForm(emptyDeviceForm)
                setAdopting(false)
                setAdoptionError('')
                setAdoptionMessage('')
              }} />}
            {adoptionError && <p className="form-error" role="alert">{adoptionError}</p>}
            {adoptionMessage && <p className="message" role="status">{adoptionMessage}</p>}
          </Discovery>}
          {user.role === 'admin' && <section className="panel account-panel" id="managed-devices">
            <div className="panel-heading"><div><h2>Connected devices</h2>
              <p>Read-only identity checks and separately opted-in measurements. Status shows the last check, not a live connection. Editing settings disables polling.</p></div></div>
            <p className="message">SNMPv1/v2c sends community strings in cleartext. Use a read-only community on a trusted management network. A compatible and configured network-management interface is required.</p>
            {deviceForm.id !== null && <DeviceConnectionForm key={deviceForm.id} form={deviceForm} busy={deviceSaving} onChange={setDeviceForm}
              onSubmit={saveDevice} onCancel={() => {
                setDeviceForm(emptyDeviceForm)
                setDeviceError('')
                setDeviceMessage('')
              }} />}
            {deviceError && <p className="form-error" role="alert">{deviceError}</p>}
            {deviceMessage && <p className="message" role="status">{deviceMessage}</p>}
            {deviceStatus !== 'ready' ? <p className="message">{deviceStatus === 'loading' ? 'Loading device connections...' : 'Device connections are unavailable.'}</p> :
              managedDevices.length === 0 ? <p className="message">No physical device connections configured.</p> :
              <div className="table-wrap"><table><thead><tr>
                <th>Name</th><th>Endpoint</th><th>Type / model</th><th>SNMP</th><th>Last check</th><th>Device identity</th><th>Polling and measurements</th><th>Actions</th>
              </tr></thead><tbody>{managedDevices.map((device) => <tr key={device.id}>
                <td>{device.name}</td><td>{device.host}:{device.port}</td>
                <td>{device.kind.toUpperCase()} / {device.model || 'not specified'}</td>
                <td>{device.snmp_version}</td><td>{device.connection_status}
                  {device.last_test_at && <><br /><small>{formatDeviceTime(device.last_test_at)}{device.last_check_source && ` (${device.last_check_source})`}</small></>}</td>
                <td>{device.sys_description || 'Not available'}{device.sys_object_id && <><br /><small>{device.sys_object_id}</small></>}
                  {device.apc_enterprise && <><br /><small>APC enterprise OID; model compatibility unverified</small></>}</td>
                <td><PollingControls key={`${device.id}-${device.poll_interval_seconds}-${device.measurements_enabled}`} device={device} busy={pollingBusy !== null}
                  onSave={(enabled, interval, measurements) => void configurePolling(device, enabled, interval, measurements)} /></td>
                <td>
                  <button type="button" onClick={() => void testDevice(device.id)}>Test read-only connection</button>
                  <button type="button" disabled={deviceSaving} onClick={() => {
                    if (!confirmDiscardAdoption()) return
                    setAdopting(false)
                    setAdoptionError('')
                    setAdoptionMessage('')
                    setDeviceError('')
                    setDeviceMessage('')
                    setDeviceForm({
                      id: device.id, name: device.name, host: device.host, port: String(device.port),
                      kind: device.kind, model: device.model || '', snmp_version: device.snmp_version, community: '',
                    })
                  }}>Edit</button>
                  <button type="button" disabled={deviceSaving} onClick={() => void deleteDevice(device.id)}>Remove</button>
                </td>
              </tr>)}</tbody></table></div>}
            <div className="panel-heading"><div><h3>Recent device activity</h3>
              <p>Configuration changes and explicit connection tests; credentials are never recorded.</p></div></div>
            {deviceEvents.length === 0 ? <p className="message">No device activity recorded.</p> :
              <div className="table-wrap"><table><thead><tr>
                <th>Time</th><th>Device</th><th>Administrator</th><th>Action</th><th>Result</th><th>Details</th>
              </tr></thead><tbody>{deviceEvents.map((event) => <tr key={event.id}>
                <td>{new Date(event.created_at).toLocaleString()}</td><td>{event.device_name}</td>
                <td>{event.actor_name}</td><td>{event.action}</td><td>{event.outcome}</td><td>{event.details}</td>
              </tr>)}</tbody></table></div>}
          </section>}
          </>}
          {settings && <>
          <div className="heading"><div><p className="eyebrow">RACKFUSE</p><h1>Settings</h1><p>Manage your account and sign-in methods.</p></div></div>
          {authError && <p className="form-error" role="alert">{authError}</p>}
          {user.has_password && <section className="panel account-panel" id="security">
            <div className="panel-heading"><div><h2>Account security</h2><p>Changing your password signs out other active sessions.</p></div></div>
            <form className="account-form" onSubmit={handlePasswordChange}>
              <label>Current password <input type="password" required maxLength={128}
                autoComplete="current-password" value={currentPassword}
                onChange={(event) => setCurrentPassword(event.target.value)} /></label>
              <label>New password <input type="password" required minLength={12} maxLength={128}
                autoComplete="new-password" value={updatedPassword}
                onChange={(event) => setUpdatedPassword(event.target.value)} /></label>
              <button type="submit">Change password</button>
            </form>
            {passwordError && <p className={passwordError.startsWith('Password updated') ? 'message' : 'form-error'}
              role="status">{passwordError}</p>}
          </section>}
          <section className="panel account-panel">
            <div className="panel-heading"><div><h2>OIDC sign-in</h2>
              <p>{!oidc.enabled ? 'No identity provider is configured.' : oidc.linked ? 'An identity is connected to this account.' : 'Connect an identity to sign in to this account.'}</p>
            </div></div>
            {oidc.enabled && <div className="account-form">
              {oidc.linked
                ? <button type="button" disabled={!user.has_password} onClick={() => void unlinkOidc()}>Disconnect identity</button>
                : <button type="button" onClick={() => void startOidc(true)}>Connect identity</button>}
              {oidc.linked && !user.has_password && <p>This is your only sign-in method and cannot be disconnected.</p>}
            </div>}
            {oidcError && <p className="form-error" role="alert">{oidcError}</p>}
          </section>
          {user.role === 'admin' && <section className="panel account-panel">
            <div className="panel-heading"><div><h2>Reverse proxy</h2>
              <p>Trust only proxies that overwrite forwarded headers. Changes take effect after a backend restart.</p></div></div>
            <p>Currently trusted: {proxySettings?.active.join(', ') || 'none'}</p>
            {proxySettings?.source === 'environment' ? <p className="message">Trusted proxies are managed by the server environment.</p> :
              <form className="account-form" onSubmit={saveProxySettings}>
                <label>Trusted proxy IP addresses (comma-separated; empty disables trust)
                  <input maxLength={2048} value={trustedProxies} onChange={(event) => setTrustedProxies(event.target.value)} />
                </label>
                <button type="submit" disabled={!proxySettings}>Save proxy settings</button>
              </form>}
            {proxyMessage && <p className="message" role="status">{proxyMessage}</p>}
          </section>}
          {user.role === 'admin' && <section className="panel account-panel">
            <div className="panel-heading"><div><h2>OIDC provider configuration</h2>
              <p>Changes can prevent OIDC-only accounts from signing in. The client secret is never displayed; enter it again when saving.</p></div></div>
            {oidcSettings?.source === 'environment' ? <p className="message">OIDC is managed by the server environment.</p> :
              <form className="account-form" onSubmit={saveOidcSettings}>
                <label>Issuer URL <input required type="url" maxLength={512} value={oidcIssuer} onChange={(event) => setOidcIssuer(event.target.value)} /></label>
                <label>Client ID <input required maxLength={512} value={oidcClientId} onChange={(event) => setOidcClientId(event.target.value)} /></label>
                <label>Client secret <input required type="password" autoComplete="new-password" maxLength={4096} value={oidcSecret} onChange={(event) => setOidcSecret(event.target.value)} /></label>
                <label>Redirect URI <input required type="url" maxLength={2048} value={oidcRedirect} onChange={(event) => setOidcRedirect(event.target.value)} /></label>
                <button type="submit">Save provider</button>
                {oidcSettings?.source === 'database' && <button type="button" onClick={() => void disableOidc()}>Disable OIDC</button>}
              </form>}
            {oidcSettingsMessage && <p className="message" role="status">{oidcSettingsMessage}</p>}
          </section>}
          {user.role === 'admin' && <section className="panel account-panel" id="accounts">
            <div className="panel-heading"><div><h2>Local accounts</h2><p>Administrators can provision viewer accounts. New accounts cannot administer users.</p></div></div>
            <form className="account-form" onSubmit={handleCreateUser}>
              <label>Username <input required minLength={3} maxLength={64} value={newUsername}
                onChange={(event) => setNewUsername(event.target.value)} /></label>
              <label>Initial password <input type="password" required minLength={12} maxLength={128}
                autoComplete="new-password" value={newPassword} onChange={(event) => setNewPassword(event.target.value)} /></label>
              <button type="submit">Create viewer</button>
            </form>
            {userError && <p className="form-error" role="alert">{userError}</p>}
            <form className="account-form" onSubmit={handleResetPassword}>
              <label>Account to reset <select required value={resetUserId} onChange={(event) => setResetUserId(event.target.value)}>
                <option value="">Select a local viewer</option>
                {users.filter((account) => account.role === 'viewer' && account.has_password).map((account) =>
                  <option key={account.id} value={account.id}>{account.username}</option>)}
              </select></label>
              <label>New password <input type="password" required minLength={12} maxLength={128}
                autoComplete="new-password" value={resetPassword} onChange={(event) => setResetPassword(event.target.value)} /></label>
              <button type="submit">Reset password</button>
            </form>
            {resetMessage && <p className="message" role="status">{resetMessage}</p>}
            <div className="table-wrap"><table><thead><tr><th>Username</th><th>Role</th><th>Status</th></tr></thead>
              <tbody>{users.map((account) => <tr key={account.id}><td>{account.username}</td><td>{account.role}</td><td>{account.is_active ? 'Active' : 'Disabled'}</td></tr>)}</tbody>
            </table></div>
          </section>}
          </>}
        </div>
      </main>
    </div>
  )
}

export default App
