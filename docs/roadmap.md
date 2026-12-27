# Development roadmap

Each milestone must be independently testable and must distinguish simulated behavior from hardware support.

1. **Foundation (in progress):** application shell, development Compose and SQLite, migrations, driver interface, simulated inventory, CI, local accounts, optional OIDC, administrator bootstrap, role-gated access, server-side sessions, encrypted SNMP credentials, and explicitly confirmed read-only SNMP identity checks. Account recovery/lifecycle management, verified hardware support, and production deployment hardening remain future work.
2. **Discovery and monitoring (in progress):** confirmed read-only discovery of explicitly supplied hosts and separately opted-in asynchronous polling of standard SNMP identity, agent uptime and supported UPS measurements. The overview shows timestamped latest samples. APC enterprise OID matching is a hint only; verified model identification and APC capability detection using the PowerNet MIB, PDU outlet readings, historical metrics, and a full fleet overview remain future work.
3. **Active management:** authorised, confirmed and audited outlet and supported UPS commands with state verification and safe handling of ambiguous outcomes.
4. **Advanced management:** configuration backups, bulk administration, verified firmware management, notifications, integrations, and additional manufacturer drivers.

Physical hardware support and compatibility are unverified. Do not enable device writes until the security and verification prerequisites are complete.
