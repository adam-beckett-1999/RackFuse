export default function Dashboard() {
  return (
    <>
      <div className="heading">
        <div>
          <p className="eyebrow">DEVICE MONITORING</p>
          <h1>Fleet overview</h1>
          <p>A view of your power infrastructure, ready for a future device integration.</p>
        </div>
        <span className="badge">Design preview</span>
      </div>
      <div className="notice">
        <strong>Device monitoring is not available yet.</strong> Administrators can explicitly test read-only
        SNMP identity access, but discovery and monitoring are not implemented. All values below are unavailable, not live readings.
      </div>
      <div className="stats" aria-label="Planned fleet statistics">
        <section><span>Connected devices</span><strong>—</strong><small>Monitoring not available</small></section>
        <section><span>Power consumption</span><strong>—</strong><small>Requires supported power readings</small></section>
        <section><span>Active alarms</span><strong>—</strong><small>Alarm monitoring not available</small></section>
      </div>
      <section className="panel" id="inventory">
        <div className="panel-heading">
          <div><h2>Device inventory</h2><p>A place for connected UPS and PDU information.</p></div>
          <span className="preview-label">Planned</span>
        </div>
        <div className="table-wrap">
          <table>
            <thead><tr><th scope="col">Device</th><th scope="col">Type</th><th scope="col">Model</th><th scope="col">Status</th><th scope="col">Last updated</th></tr></thead>
          </table>
        </div>
        <div className="inventory-empty">
          <h3>Device monitoring is coming later</h3>
          <p>Once supported, devices and their latest readings will appear here. There are no live monitoring readings yet.</p>
        </div>
      </section>
      <section className="panel device-details">
        <div>
          <p className="eyebrow">PLANNED DEVICE DETAILS</p>
          <h2>Information from the device</h2>
          <p>Future integrations should detect the manufacturer and model from a device query rather than asking you to enter the model. If identification is unavailable, it will be shown as unknown.</p>
        </div>
        <div className="detail-grid">
          <div><span>Manufacturer / model</span><strong>Unavailable</strong></div>
          <div><span>Device status</span><strong>Unavailable</strong></div>
          <div><span>Power / load</span><strong>Unavailable</strong></div>
          <div><span>Last reading</span><strong>Unavailable</strong></div>
        </div>
      </section>
    </>
  )
}
