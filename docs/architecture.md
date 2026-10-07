# Architecture

## End-to-end flow

```mermaid
flowchart LR
    S[CSV replay or future sensor] --> C[Connector]
    C --> N[Normalizer]
    N --> E[(Event store)]
    E --> R[Rule engine]
    E --> RF[Random Forest]
    E --> IF[Isolation Forest]
    R --> RS[Risk fusion]
    RF --> RS
    IF --> RS
    RS --> A[Alerts]
    A --> I[Incident correlation]
    I --> D[SOC dashboard]
    D --> P[Approval-gated playbook]
    P --> L[(Response audit log)]
```

## Design boundaries

The connector owns source-specific reading. The normalizer is the only component allowed to translate external field names. Every detector operates on the same normalized event frame. The dashboard reads stored evidence and invokes application services; it does not contain detection logic.

DuckDB is appropriate for the local, single-user MVP. A multi-user or high-ingestion deployment can replace it behind the storage interface with PostgreSQL and a dedicated analytical store.

## Future connectors

1. `SuricataEveConnector` for newline-delimited EVE JSON.
2. `MqttConnector` for explicitly authorized telemetry topics.
3. `SyslogConnector` for gateways and Linux-based IoT controllers.
4. `VendorApiConnector` for authenticated, documented device management APIs.
5. `PassiveSensorConnector` for an isolated test-lab network mirror.

Active scanning is a separate future subsystem and must not be hidden inside a log connector.

