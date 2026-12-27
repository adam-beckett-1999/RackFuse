import { formatDeviceTime, type ManagedDevice } from './devices'

type Props = {
  isAdmin: boolean
  devices: ManagedDevice[]
  deviceStatus: 'loading' | 'ready' | 'error'
  onRetry: () => void
}

export default function Dashboard({ isAdmin, devices, deviceStatus, onRetry }: Props) {
  const successful = devices.filter((device) => device.connection_status === 'connected').length
  const failed = devices.filter((device) => device.connection_status === 'failed').length
  const untested = devices.filter((device) => device.connection_status === 'untested').length

  return (
    <>
      <div className="heading">
        <div>
          <p className="eyebrow">DEVICE INVENTORY</p>
          <h1>Fleet overview</h1>
          <p>Saved devices and the results of their most recent identity checks.</p>
        </div>
      </div>
      <div className="notice">
        <strong>These are not power readings.</strong> Identity checks run manually or through opt-in
        polling; the results show the last check, not current device health. Power readings and alarms are not available.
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
            <section className="panel">
              <div className="panel-heading">
                <div><h2>Device inventory</h2><p>{devices.length} saved {devices.length === 1 ? 'device' : 'devices'}</p></div>
                <a href="#managed-devices">Manage devices</a>
              </div>
              {devices.length === 0 ? (
                <div className="inventory-empty">
                  <h3>No devices configured</h3>
                  <p>Add a device connection below, then explicitly test its identity.</p>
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
