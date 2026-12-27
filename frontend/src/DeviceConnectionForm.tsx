import { useEffect, useRef, type FormEvent } from 'react'
import type { DeviceForm } from './devices'

type Props = {
  form: DeviceForm
  busy: boolean
  onChange: (form: DeviceForm) => void
  onSubmit: (event: FormEvent<HTMLFormElement>) => void
  onCancel: () => void
}

export default function DeviceConnectionForm({ form, busy, onChange, onSubmit, onCancel }: Props) {
  const editing = form.id !== null
  const nameInput = useRef<HTMLInputElement>(null)

  useEffect(() => {
    nameInput.current?.focus()
  }, [])

  return (
    <>
      <div className="panel-heading"><div>
        <h3>{editing ? 'Edit device connection' : 'Add discovered device'}</h3>
        {!editing && <p>Selected: {form.host}:{form.port} ({form.snmp_version}). Re-enter the read-only community to save it securely.</p>}
      </div></div>
      <form className="account-form device-form" onSubmit={onSubmit}>
        <label>Device name <input ref={nameInput} required maxLength={128} value={form.name} disabled={busy}
          onChange={(event) => onChange({ ...form, name: event.target.value })} /></label>
        {editing && <>
          <label>Host or IP address <input required maxLength={253} value={form.host} disabled={busy}
            onChange={(event) => onChange({ ...form, host: event.target.value })} /></label>
          <label>Port <input required type="number" min={1} max={65535} value={form.port} disabled={busy}
            onChange={(event) => onChange({ ...form, port: event.target.value })} /></label>
        </>}
        <label>Type <select value={form.kind} disabled={busy}
          onChange={(event) => onChange({ ...form, kind: event.target.value as 'ups' | 'pdu' })}>
          <option value="ups">UPS</option><option value="pdu">PDU</option>
        </select></label>
        <label>Model (label only) <input maxLength={128} value={form.model} disabled={busy}
          onChange={(event) => onChange({ ...form, model: event.target.value })} /></label>
        {editing && <label>SNMP version <select value={form.snmp_version} disabled={busy}
          onChange={(event) => onChange({ ...form, snmp_version: event.target.value as 'v1' | 'v2c' })}>
          <option value="v1">SNMPv1</option><option value="v2c">SNMPv2c</option>
        </select></label>}
        <label>Community string {editing && '(leave blank to keep current)'}
          <input type="password" autoComplete="new-password" maxLength={255} required={!editing}
            value={form.community} disabled={busy}
            onChange={(event) => onChange({ ...form, community: event.target.value })} />
        </label>
        <button type="submit" disabled={busy}>{editing ? 'Save device changes' : 'Add device'}</button>
        <button type="button" disabled={busy} onClick={onCancel}>{editing ? 'Cancel edit' : 'Cancel add'}</button>
      </form>
    </>
  )
}
