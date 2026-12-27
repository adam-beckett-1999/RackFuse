import { useEffect, useState } from 'react'
import { deviceTimestamp, formatDeviceTime, type ManagedDevice } from './devices'

type Props = {
  isAdmin: boolean
  devices: ManagedDevice[]
  deviceStatus: 'loading' | 'ready' | 'error'
  onRetry: () => void
}

function value(value: number | null, unit: string) {
  return value === null ? 'Unavailable' : `${value} ${unit}`
}

function MeasurementCard({ device, now }: { device: ManagedDevice; now: number }) {
  const readings = device.measurements
  const sampledAt = device.measurements_at ? deviceTimestamp(device.measurements_at) : NaN
  const stale = !Number.isFinite(sampledAt) || sampledAt > now + 30000 || now - sampledAt > device.poll_interval_seconds * 2000
  const battery = ['Unknown', 'Normal', 'Low', 'Depleted']
  const source = ['Other', 'None', 'Normal', 'Bypass', 'Battery', 'Booster', 'Reducer']

  return (
    <article className="panel measurement-card">
      <h3>{device.name}</h3>
      {!device.measurements_enabled ? (
        <p>Measurements disabled. Enable them in device polling settings.</p>
      ) : device.measurements_status === 'failed' ? (
        <p role="status">Measurement or identity request failed{device.measurements_at ? ` at ${formatDeviceTime(device.measurements_at)}` : ''}. No current readings are available.</p>
      ) : !readings || !device.measurements_at ? (
        <p>Waiting for the first measurement poll.</p>
      ) : (
        <>
          <p>Sampling started {formatDeviceTime(device.measurements_at)}{stale ? ' — stale; polling may be delayed or stopped' : ''}.</p>
          {device.measurements_status === 'partial' && <p role="status">Some values were invalid and are unavailable: {readings.warnings.join(', ')}.</p>}
          <dl className="measurement-grid">
            <div><dt>SNMP agent uptime counter</dt><dd>{readings.agent_uptime_ticks === null ? 'Unavailable' : `${readings.agent_uptime_ticks / 100} s`}</dd></div>
            {device.kind === 'ups' && <>
              <div><dt>Battery status</dt><dd>{readings.battery_status === null ? 'Unavailable' : battery[readings.battery_status - 1]}</dd></div>
              <div><dt>Battery charge</dt><dd>{value(readings.battery_charge_percent, '%')}</dd></div>
              <div><dt>Estimated battery runtime</dt><dd>{value(readings.battery_minutes, 'min')}</dd></div>
              <div><dt>Battery voltage (DC)</dt><dd>{value(readings.battery_voltage_v, 'V')}</dd></div>
              <div><dt>Battery current (DC)</dt><dd>{value(readings.battery_current_a, 'A')}</dd></div>
              <div><dt>Output source</dt><dd>{readings.output_source === null ? 'Unavailable' : source[readings.output_source - 1]}</dd></div>
            </>}
          </dl>
          {device.kind === 'ups' && (
            readings.output_lines.length === 0 ? <p>UPS output-line measurements are unavailable.</p> :
              <div className="table-wrap">
                <table>
                  <thead><tr><th>Output line</th><th>Voltage (RMS)</th><th>Current (RMS)</th><th>True power</th><th>Load</th></tr></thead>
                  <tbody>{readings.output_lines.map((line) => <tr key={line.index}>
                    <td>{line.index}</td><td>{value(line.voltage_v, 'V')}</td><td>{value(line.current_a, 'A')}</td>
                    <td>{value(line.power_w, 'W')}</td><td>{value(line.load_percent, '%')}</td>
                  </tr>)}</tbody>
                </table>
                {readings.output_truncated && <p>Output table limited to eight rows per measurement.</p>}
              </div>
          )}
        </>
      )}
      {device.kind === 'pdu' && <p>PDU outlet state and power measurements are not supported yet.</p>}
    </article>
  )
}

export default function Dashboard({ isAdmin, devices, deviceStatus, onRetry }: Props) {
  const [now, setNow] = useState(Date.now)
  useEffect(() => {
    const timer = window.setInterval(() => setNow(Date.now()), 10000)
    return () => window.clearInterval(timer)
  }, [])
  const successful = devices.filter((device) => device.connection_status === 'connected').length
  const failed = devices.filter((device) => device.connection_status === 'failed').length
  const untested = devices.filter((device) => device.connection_status === 'untested').length

  return (
    <>
      <div className="heading">
        <div>
          <p className="eyebrow">DEVICE INVENTORY</p>
          <h1>Fleet overview</h1>
          <p>Latest saved device checks and opted-in standard measurements.</p>
        </div>
      </div>
      <div className="notice">
        Readings are sampled, not live guarantees of device health. Standard UPS measurements depend on device
        support; unavailable values are not zero. Agent uptime is a counter that wraps. Alarms and PDU outlets are not available.
      </div>
      <section id="inventory">
        {!isAdmin ? (
          <div className="panel inventory-empty">
            <h2>Device inventory is restricted</h2>
            <p>Only administrators can view and manage saved device connections.</p>
          </div>
        ) : deviceStatus === 'loading' ? (
          <p role="status">Loading device inventory...</p>
        ) : deviceStatus === 'error' ? (
          <div className="panel inventory-empty">
            <p role="alert">Unable to load device inventory and activity.</p>
            <button type="button" onClick={onRetry}>Retry</button>
          </div>
        ) : (
          <>
            <div className="stats" aria-label="Last identity check results">
              <section><span>Successful checks</span><strong>{successful}</strong><small>Last check succeeded</small></section>
              <section><span>Failed checks</span><strong>{failed}</strong><small>Last check failed</small></section>
              <section><span>Not yet tested</span><strong>{untested}</strong><small>No current test result</small></section>
            </div>
            {devices.length > 0 && <section aria-label="Device measurements">
              <h2>Latest measurements</h2>
              {devices.map((device) => <MeasurementCard key={device.id} device={device} now={now} />)}
            </section>}
            <section className="panel">
              <div className="panel-heading">
                <div><h2>Device inventory</h2><p>{devices.length} saved {devices.length === 1 ? 'device' : 'devices'}</p></div>
                <a href="#managed-devices">Manage devices</a>
              </div>
              {devices.length === 0 ? (
                <div className="inventory-empty">
                  <h3>No devices configured</h3>
                  <p><a href="#discovery">Discover a device</a> to add a connection.</p>
                </div>
              ) : (
                <div className="table-wrap">
                  <table>
                    <thead><tr><th scope="col">Device</th><th scope="col">Type</th><th scope="col">Model label</th><th scope="col">Last identity check</th><th scope="col">Tested at</th></tr></thead>
                    <tbody>{devices.map((device) => (
                      <tr key={device.id}>
                        <td>{device.name}</td>
                        <td>{device.kind.toUpperCase()}</td>
                        <td>{device.model || 'Not specified'}</td>
                        <td>{device.connection_status === 'connected' ? 'Succeeded' : device.connection_status === 'failed' ? 'Failed' : 'Not tested'}</td>
                        <td>{device.last_test_at ? formatDeviceTime(device.last_test_at) : 'Not tested'}</td>
                      </tr>
                    ))}</tbody>
                  </table>
                </div>
              )}
            </section>
          </>
        )}
      </section>
    </>
  )
}
