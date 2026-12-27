import { useState, type FormEvent, type ReactNode } from 'react'

type Result = {
  host: string
  success: boolean
  message: string
  sys_description: string | null
  sys_object_id: string | null
  apc_enterprise: boolean
}

type Props = {
  csrfToken: string
  onSelect: (host: string, port: number, version: 'v1' | 'v2c') => void
  onStart: () => boolean
  disabled: boolean
  children?: ReactNode
}

export default function Discovery({ csrfToken, onSelect, onStart, disabled, children }: Props) {
  const [hosts, setHosts] = useState('')
  const [port, setPort] = useState('161')
  const [version, setVersion] = useState<'v1' | 'v2c'>('v2c')
  const [community, setCommunity] = useState('')
  const [results, setResults] = useState<Result[]>([])
  const [resultSettings, setResultSettings] = useState<{ port: number; version: 'v1' | 'v2c' } | null>(null)
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)

  async function discover(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    setError('')
    const targets = hosts.split(/[\s,]+/).filter(Boolean)
    if (targets.length < 1 || targets.length > 16) {
      setError('Enter between 1 and 16 individual hosts.')
      return
    }
    if (!window.confirm(
      `Send one read-only SNMP identity request to each of ${targets.length} specified hosts? ` +
      'SNMPv1/v2c community strings are sent without encryption. Only probe networks you are authorized to access.',
    )) return
    if (!onStart()) return
    setBusy(true)
    setResults([])
    setResultSettings(null)
    try {
      const response = await fetch('/api/devices/discover', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json', 'X-CSRF-Token': csrfToken },
        body: JSON.stringify({ hosts: targets, port: Number(port), snmp_version: version, community, confirmed: true }),
      })
      if (!response.ok) throw new Error('Discovery failed')
      setResults((await response.json()) as Result[])
      setResultSettings({ port: Number(port), version })
    } catch {
      setError('Discovery failed. Check the hosts, connection settings and API, then try again.')
    } finally {
      setCommunity('')
      setBusy(false)
    }
  }

  return (
    <section className="panel account-panel" id="discovery">
      <div className="panel-heading"><div><h2>Discover devices</h2>
        <p>Query up to 16 explicitly entered hosts. No subnet scanning or automatic adoption is performed.</p></div></div>
      <form className="account-form" onSubmit={discover}>
        <label>Hosts or IP addresses (one per line or comma-separated)
          <textarea required maxLength={4064} value={hosts} disabled={busy || disabled}
            onChange={(event) => setHosts(event.target.value)} />
        </label>
        <label>Port <input required type="number" min={1} max={65535} value={port} disabled={busy || disabled}
          onChange={(event) => setPort(event.target.value)} /></label>
        <label>SNMP version <select value={version} disabled={busy || disabled}
          onChange={(event) => setVersion(event.target.value as 'v1' | 'v2c')}>
          <option value="v1">SNMPv1</option><option value="v2c">SNMPv2c</option>
        </select></label>
        <label>Read-only community string <input required type="password" autoComplete="new-password"
          maxLength={255} value={community} disabled={busy || disabled} onChange={(event) => setCommunity(event.target.value)} /></label>
        <button type="submit" disabled={busy || disabled}>{busy ? 'Discovering...' : 'Discover hosts'}</button>
      </form>
      {error && <p className="form-error" role="alert">{error}</p>}
      {results.length > 0 && resultSettings && <div className="table-wrap"><table>
        <thead><tr><th>Host</th><th>Result</th><th>System identity</th><th>Action</th></tr></thead>
        <tbody>{results.map((result) => <tr key={result.host}>
          <td>{result.host}</td><td>{result.message}</td>
          <td>{result.sys_description || 'Not available'}
            {result.sys_object_id && <><br /><small>{result.sys_object_id}</small></>}
            {result.apc_enterprise && <><br /><small>APC enterprise OID; model compatibility unverified</small></>}</td>
          <td>{result.success && <button type="button" disabled={disabled} onClick={() => {
            onSelect(result.host, resultSettings.port, resultSettings.version)
          }}>Add device</button>}</td>
        </tr>)}</tbody>
      </table></div>}
      {children}
    </section>
  )
}
