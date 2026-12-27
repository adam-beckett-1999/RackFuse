import { useState, type FormEvent } from 'react'
import type { ManagedDevice } from './devices'

type Props = {
  device: ManagedDevice
  busy: boolean
  onSave: (enabled: boolean, interval: number, measurements: boolean) => void
}

export default function PollingControls({ device, busy, onSave }: Props) {
  const [interval, setInterval] = useState(String(device.poll_interval_seconds))
  const [measurements, setMeasurements] = useState(device.measurements_enabled)
  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    onSave(true, Number(interval), measurements)
  }

  return (
    <form className="polling-controls" onSubmit={submit}>
      <span>{device.polling_enabled ? `Enabled (every ${device.poll_interval_seconds}s)` : 'Disabled'}</span>
      <label>Interval (seconds)
        <input aria-label={`Polling interval for ${device.name}`} type="number" min={30} max={3600} required
          value={interval} disabled={busy} onChange={(event) => setInterval(event.target.value)} />
      </label>
      <label className="measurements-checkbox">
        <input type="checkbox" checked={measurements} disabled={busy}
          onChange={(event) => setMeasurements(event.target.checked)} />
        Collect standard read-only measurements
      </label>
      <span>Measurements currently {device.measurements_enabled ? 'enabled' : 'disabled'}</span>
      <button type="submit" disabled={busy}>{device.polling_enabled ? 'Update polling' : 'Enable polling'}</button>
      {device.polling_enabled && <button type="button" disabled={busy}
        onClick={() => onSave(false, device.poll_interval_seconds, false)}>Disable polling</button>}
    </form>
  )
}
