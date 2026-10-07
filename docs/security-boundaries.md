# Security and device safety boundaries

## Current MVP

- Processes local CSV/TSV telemetry.
- Replays events without transmitting packets.
- Recommends and records simulated responses.
- Does not store device credentials.
- Does not perform vulnerability scans.
- Does not enforce network controls.

## Future physical-device sequence

1. Obtain written authorization and vendor documentation.
2. Inventory the device, controller, telemetry modem, and any payment terminal separately.
3. Reproduce the network in an isolated lab or use a spare device.
4. Establish a passive traffic baseline.
5. Integrate authenticated, read-only management interfaces.
6. Define device-specific safety limits and maintenance windows.
7. Test any active probe against the lab device first.
8. Require approval, rate limits, timeout, stop conditions, and complete audit logging.
9. Keep payment processing segmented and exclude payment payloads from collection.
10. Allow only explicitly approved and reversible response actions.

AI may summarize evidence and recommend a playbook. It must not bypass authorization, deterministic policy checks, or the response audit log.

