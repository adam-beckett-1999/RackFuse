import { useState, type FormEvent } from 'react'
import type { ManagedDevice } from './devices'

type Props = {
  device: ManagedDevice
  busy: boolean
  onSave: (enabled: boolean, interval: number) => void
}

export default function PollingControls({ device, busy, onSave }: Props) {
  const [interval, setInterval] = useState(String(device.poll_interval_seconds))
  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    onSave(true, Number(interval))
  }

  return (
    <form className="polling-controls" onSubmit={submit}>
      <span>{device.polling_enabled ? `Enabled (every ${device.poll_interval_seconds}s)` : 'Disabled'}</span>
      <label>Interval (seconds)
        <input aria-label={`Polling interval for ${device.name}`} type="number" min={30} max={3600} required
          value={interval} disabled={busy} onChange={(event) => setInterval(event.target.value)} />
      </label>
      <button type="submit" disabled={busy}>{device.polling_enabled ? 'Update interval' : 'Enable polling'}</button>
      {device.polling_enabled && <button type="button" disabled={busy}
        onClick={() => onSave(false, device.poll_interval_seconds)}>Disable polling</button>}
    </form>
  )
}
