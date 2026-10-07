from __future__ import annotations

from pathlib import Path

from reportlab.graphics.shapes import Drawing, Line, Polygon, Rect, String
from reportlab.lib import colors
from reportlab.lib.colors import HexColor
from reportlab.lib.enums import TA_LEFT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import (
    HRFlowable,
    PageBreak,
    Paragraph,
    Preformatted,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)

PROJECT_ROOT = Path(__file__).resolve().parents[1]
OUTPUT_PATH = PROJECT_ROOT / "output/pdf/IoT_AI_IDS_Complete_Development_Guide.pdf"

NAVY = HexColor("#07111F")
PANEL = HexColor("#102238")
TEAL = HexColor("#16A98C")
LIGHT_TEAL = HexColor("#DDF7F1")
BLUE = HexColor("#3478C6")
LIGHT_BLUE = HexColor("#E8F2FF")
RED = HexColor("#C63E59")
ORANGE = HexColor("#D36D2C")
AMBER = HexColor("#B27B10")
INK = HexColor("#182330")
MUTED = HexColor("#5F6F80")
LIGHT = HexColor("#F4F7FA")
BORDER = HexColor("#D8E1EA")
WHITE = colors.white


def styles() -> dict[str, ParagraphStyle]:
    base = getSampleStyleSheet()
    return {
        "cover_title": ParagraphStyle(
            "CoverTitle",
            parent=base["Title"],
            fontName="Helvetica-Bold",
            fontSize=28,
            leading=32,
            textColor=WHITE,
            alignment=TA_LEFT,
            spaceAfter=9,
        ),
        "cover_subtitle": ParagraphStyle(
            "CoverSubtitle",
            parent=base["BodyText"],
            fontName="Helvetica",
            fontSize=12,
            leading=18,
            textColor=HexColor("#D6E6F5"),
        ),
        "cover_table": ParagraphStyle(
            "CoverTable",
            parent=base["BodyText"],
            fontName="Helvetica",
            fontSize=8,
            leading=11,
            textColor=WHITE,
        ),
        "h1": ParagraphStyle(
            "Heading1Custom",
            parent=base["Heading1"],
            fontName="Helvetica-Bold",
            fontSize=20,
            leading=24,
            textColor=NAVY,
            spaceBefore=2,
            spaceAfter=10,
        ),
        "h2": ParagraphStyle(
            "Heading2Custom",
            parent=base["Heading2"],
            fontName="Helvetica-Bold",
            fontSize=13,
            leading=16,
            textColor=TEAL,
            spaceBefore=10,
            spaceAfter=6,
        ),
        "body": ParagraphStyle(
            "BodyCustom",
            parent=base["BodyText"],
            fontName="Helvetica",
            fontSize=9.2,
            leading=13.5,
            textColor=INK,
            spaceAfter=7,
        ),
        "small": ParagraphStyle(
            "SmallCustom",
            parent=base["BodyText"],
            fontName="Helvetica",
            fontSize=7.7,
            leading=10.5,
            textColor=MUTED,
        ),
        "bullet": ParagraphStyle(
            "BulletCustom",
            parent=base["BodyText"],
            fontName="Helvetica",
            fontSize=8.9,
            leading=12.5,
            leftIndent=13,
            firstLineIndent=-8,
            textColor=INK,
            spaceAfter=4,
        ),
        "number": ParagraphStyle(
            "NumberCustom",
            parent=base["BodyText"],
            fontName="Helvetica",
            fontSize=8.9,
            leading=12.5,
            leftIndent=20,
            firstLineIndent=-17,
            textColor=INK,
            spaceAfter=5,
        ),
        "callout": ParagraphStyle(
            "CalloutCustom",
            parent=base["BodyText"],
            fontName="Helvetica-Bold",
            fontSize=9,
            leading=13,
            textColor=NAVY,
        ),
        "code": ParagraphStyle(
            "CodeCustom",
            parent=base["Code"],
            fontName="Courier",
            fontSize=7.7,
            leading=10.5,
            leftIndent=8,
            rightIndent=8,
            borderColor=HexColor("#24364A"),
            borderWidth=0.7,
            borderPadding=8,
            backColor=LIGHT_BLUE,
            textColor=NAVY,
            spaceBefore=4,
            spaceAfter=9,
        ),
        "table_head": ParagraphStyle(
            "TableHead",
            parent=base["BodyText"],
            fontName="Helvetica-Bold",
            fontSize=8,
            leading=10,
            textColor=WHITE,
        ),
        "table": ParagraphStyle(
            "TableBody",
            parent=base["BodyText"],
            fontName="Helvetica",
            fontSize=7.7,
            leading=10,
            textColor=INK,
        ),
    }


S = styles()


def p(text: str, style: str = "body") -> Paragraph:
    return Paragraph(text, S[style])


def bullets(items: list[str]) -> list[Paragraph]:
    return [p(f"- {item}", "bullet") for item in items]


def numbered(items: list[str], start: int = 1) -> list[Paragraph]:
    return [p(f"{index}. {item}", "number") for index, item in enumerate(items, start=start)]


def callout(title: str, text: str, background: colors.Color = LIGHT_TEAL) -> Table:
    content = p(f"<b>{title}</b><br/>{text}", "body")
    table = Table([[content]], colWidths=[176 * mm])
    table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, -1), background),
                ("BOX", (0, 0), (-1, -1), 0.8, TEAL),
                ("LEFTPADDING", (0, 0), (-1, -1), 10),
                ("RIGHTPADDING", (0, 0), (-1, -1), 10),
                ("TOPPADDING", (0, 0), (-1, -1), 8),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 8),
            ]
        )
    )
    return table


def table(
    headings: list[str],
    rows: list[list[str]],
    widths: list[float],
    *,
    header_color: colors.Color = NAVY,
) -> Table:
    data = [[p(item, "table_head") for item in headings]]
    data.extend([[p(str(item), "table") for item in row] for row in rows])
    result = Table(data, colWidths=widths, repeatRows=1, hAlign="LEFT")
    result.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), header_color),
                ("ROWBACKGROUNDS", (0, 1), (-1, -1), [WHITE, LIGHT]),
                ("GRID", (0, 0), (-1, -1), 0.45, BORDER),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("LEFTPADDING", (0, 0), (-1, -1), 6),
                ("RIGHTPADDING", (0, 0), (-1, -1), 6),
                ("TOPPADDING", (0, 0), (-1, -1), 5),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
            ]
        )
    )
    return result


def architecture_drawing() -> Drawing:
    width, height = 500, 155
    drawing = Drawing(width, height)
    labels = [
        ("IoT logs", 2, 96, 65, 36, BLUE),
        ("Connector", 82, 96, 65, 36, TEAL),
        ("Normalizer", 162, 96, 65, 36, TEAL),
        ("Event store", 242, 96, 65, 36, NAVY),
        ("Detectors", 322, 96, 65, 36, ORANGE),
        ("Risk score", 402, 96, 65, 36, RED),
        ("Alerts", 122, 22, 65, 36, ORANGE),
        ("Incidents", 217, 22, 65, 36, RED),
        ("Dashboard", 312, 22, 65, 36, NAVY),
        ("Response", 407, 22, 65, 36, TEAL),
    ]
    for label, x, y, box_width, box_height, color in labels:
        drawing.add(
            Rect(x, y, box_width, box_height, rx=5, ry=5, fillColor=color, strokeColor=color)
        )
        drawing.add(
            String(
                x + box_width / 2,
                y + 14,
                label,
                fontName="Helvetica-Bold",
                fontSize=7.5,
                fillColor=WHITE,
                textAnchor="middle",
            )
        )
    for x1, y1, x2, y2 in [
        (67, 114, 82, 114),
        (147, 114, 162, 114),
        (227, 114, 242, 114),
        (307, 114, 322, 114),
        (387, 114, 402, 114),
        (435, 96, 435, 72),
        (435, 72, 154, 72),
        (154, 72, 154, 58),
        (187, 40, 217, 40),
        (282, 40, 312, 40),
        (377, 40, 407, 40),
    ]:
        drawing.add(Line(x1, y1, x2, y2, strokeColor=MUTED, strokeWidth=1.3))
        if x2 > x1:
            drawing.add(
                Polygon(
                    [x2, y2, x2 - 5, y2 + 3, x2 - 5, y2 - 3], fillColor=MUTED, strokeColor=MUTED
                )
            )
        elif y2 < y1:
            drawing.add(
                Polygon(
                    [x2, y2, x2 - 3, y2 + 5, x2 + 3, y2 + 5], fillColor=MUTED, strokeColor=MUTED
                )
            )
    drawing.add(
        String(
            250,
            145,
            "IoT AI IDS end-to-end security workflow",
            fontName="Helvetica-Bold",
            fontSize=9,
            fillColor=NAVY,
            textAnchor="middle",
        )
    )
    return drawing


def device_drawing() -> Drawing:
    width, height = 500, 174
    drawing = Drawing(width, height)
    nodes = [
        ("Vending machine", 15, 104, 105, 42, NAVY),
        ("Passive sensor", 160, 104, 105, 42, BLUE),
        ("Edge gateway", 305, 104, 105, 42, TEAL),
        ("IoT AI IDS", 377, 25, 105, 42, RED),
        ("Vendor API", 160, 25, 105, 42, ORANGE),
    ]
    for label, x, y, box_width, box_height, color in nodes:
        drawing.add(
            Rect(x, y, box_width, box_height, rx=6, ry=6, fillColor=color, strokeColor=color)
        )
        drawing.add(
            String(
                x + box_width / 2,
                y + 17,
                label,
                fontName="Helvetica-Bold",
                fontSize=8,
                fillColor=WHITE,
                textAnchor="middle",
            )
        )
    arrows = [
        (120, 125, 160, 125, "traffic copy"),
        (265, 125, 305, 125, "events"),
        (357, 104, 421, 67, "TLS"),
        (120, 114, 160, 46, "approved API"),
        (265, 46, 377, 46, "read-only"),
    ]
    for x1, y1, x2, y2, label in arrows:
        drawing.add(Line(x1, y1, x2, y2, strokeColor=MUTED, strokeWidth=1.4))
        drawing.add(
            Polygon([x2, y2, x2 - 5, y2 + 3, x2 - 5, y2 - 3], fillColor=MUTED, strokeColor=MUTED)
        )
        drawing.add(
            String(
                (x1 + x2) / 2,
                (y1 + y2) / 2 + 5,
                label,
                fontName="Helvetica",
                fontSize=6.5,
                fillColor=MUTED,
                textAnchor="middle",
            )
        )
    drawing.add(
        String(
            15,
            157,
            "Preferred physical-device connection model",
            fontName="Helvetica-Bold",
            fontSize=10,
            fillColor=NAVY,
        )
    )
    return drawing


def first_page(canvas, doc) -> None:
    canvas.saveState()
    canvas.setFillColor(NAVY)
    canvas.rect(0, 0, A4[0], A4[1], fill=1, stroke=0)
    canvas.setFillColor(TEAL)
    canvas.rect(0, A4[1] - 13 * mm, A4[0], 13 * mm, fill=1, stroke=0)
    canvas.setFillColor(HexColor("#24415C"))
    canvas.circle(A4[0] - 12 * mm, 26 * mm, 63 * mm, fill=1, stroke=0)
    canvas.setFillColor(TEAL)
    canvas.circle(A4[0] - 10 * mm, 24 * mm, 35 * mm, fill=1, stroke=0)
    canvas.setFillColor(WHITE)
    canvas.setFont("Helvetica", 7)
    canvas.drawRightString(A4[0] - 14 * mm, 10 * mm, "IoT AI IDS project guide - 7 October 2026")
    canvas.restoreState()


def later_pages(canvas, doc) -> None:
    canvas.saveState()
    canvas.setFillColor(NAVY)
    canvas.rect(0, A4[1] - 13 * mm, A4[0], 13 * mm, fill=1, stroke=0)
    canvas.setFillColor(WHITE)
    canvas.setFont("Helvetica-Bold", 8)
    canvas.drawString(17 * mm, A4[1] - 8.5 * mm, "IoT AI IDS - Complete Development Guide")
    canvas.setStrokeColor(BORDER)
    canvas.line(17 * mm, 14 * mm, A4[0] - 17 * mm, 14 * mm)
    canvas.setFillColor(MUTED)
    canvas.setFont("Helvetica", 7)
    canvas.drawString(17 * mm, 9 * mm, "Local IoT IDS/SIEM MVP and future device roadmap")
    canvas.drawRightString(A4[0] - 17 * mm, 9 * mm, f"Page {doc.page}")
    canvas.restoreState()


def build_story() -> list[object]:
    story: list[object] = []

    story.extend(
        [
            Spacer(1, 45 * mm),
            p("IOT AI IDS", "cover_title"),
            p("Complete Development Guide", "cover_title"),
            Spacer(1, 3 * mm),
            p(
                "A practical build plan for an IoT-focused intrusion detection and SIEM platform - "
                "from dataset ingestion and machine learning to live sensors, physical vending "
                "machines, and guarded AI-assisted mitigation.",
                "cover_subtitle",
            ),
            Spacer(1, 18 * mm),
            Table(
                [
                    [p("CURRENT STAGE", "table_head"), p("WORKING LOCAL MVP", "table_head")],
                    [
                        p("Platform", "cover_table"),
                        p("Python 3.12, DuckDB, scikit-learn, Streamlit", "cover_table"),
                    ],
                    [
                        p("Implemented", "cover_table"),
                        p(
                            "Ingest, normalize, detect, score, alert, correlate, investigate, simulate",
                            "cover_table",
                        ),
                    ],
                    [
                        p("Next evidence", "cover_table"),
                        p("TON_IoT train/test evaluation and threshold calibration", "cover_table"),
                    ],
                ],
                colWidths=[45 * mm, 108 * mm],
                style=TableStyle(
                    [
                        ("BACKGROUND", (0, 0), (-1, 0), TEAL),
                        ("BACKGROUND", (0, 1), (-1, -1), HexColor("#102238")),
                        ("TEXTCOLOR", (0, 1), (-1, -1), WHITE),
                        ("GRID", (0, 0), (-1, -1), 0.5, HexColor("#35516B")),
                        ("VALIGN", (0, 0), (-1, -1), "TOP"),
                        ("LEFTPADDING", (0, 0), (-1, -1), 8),
                        ("RIGHTPADDING", (0, 0), (-1, -1), 8),
                        ("TOPPADDING", (0, 0), (-1, -1), 7),
                        ("BOTTOMPADDING", (0, 0), (-1, -1), 7),
                    ]
                ),
            ),
            Spacer(1, 8 * mm),
            p("Prepared as a working implementation and execution reference.", "cover_subtitle"),
            PageBreak(),
        ]
    )

    story.extend(
        [
            p("1. Project direction and scope", "h1"),
            p(
                "IoT AI IDS is an IoT-first mini-SIEM and intrusion detection platform. The goal is not "
                "to recreate every Microsoft Sentinel or Splunk feature immediately. The correct first "
                "goal is one complete, explainable security workflow that can later accept live sources.",
            ),
            callout(
                "First milestone",
                "An event enters the platform, is normalized, analyzed by rules and models, assigned a "
                "risk score, converted into alerts, correlated into an incident, investigated in the "
                "dashboard, and finished with an audited simulated response.",
            ),
            Spacer(1, 4 * mm),
            architecture_drawing(),
            p("What the MVP includes", "h2"),
            *bullets(
                [
                    "Network-flow CSV and TSV ingestion through a reusable connector interface.",
                    "Stable IoT asset identity, normalized event storage, and event exploration.",
                    "Behavioral rules, Random Forest classification, and Isolation Forest anomaly detection.",
                    "Explainable 0-100 risk fusion, alert generation, and five-minute incident correlation.",
                    "SOC overview, queues, investigation workspace, replay lab, detection health, and response log.",
                    "Only simulated mitigation; no firewall, device, or external service is changed.",
                ]
            ),
            p("Deliberately postponed", "h2"),
            *bullets(
                [
                    "Production-scale search clusters, Kafka, Kubernetes, cloud tenancy, and multi-user RBAC.",
                    "Physical IoT scanning, autonomous firewall enforcement, and unapproved device access.",
                    "Deep learning or generative AI before the deterministic pipeline is reliable.",
                ]
            ),
            PageBreak(),
        ]
    )

    story.extend(
        [
            p("2. Current implementation status", "h1"),
            p(
                "The local application is implemented under the Major folder. A deterministic dataset is "
                "included so every subsystem can be demonstrated before the research dataset is added.",
            ),
            table(
                ["Area", "Implemented result"],
                [
                    [
                        "Environment",
                        "Python 3.12 and a local virtual environment under Major/.venv.",
                    ],
                    ["Data", "760 deterministic network events representing five IoT assets."],
                    [
                        "Storage",
                        "DuckDB tables for assets, events, alerts, incidents, actions, and model runs.",
                    ],
                    [
                        "Detection",
                        "Four YAML rules, binary Random Forest, optional attack-type classifier, and Isolation Forest.",
                    ],
                    [
                        "Operations",
                        "417 demo alerts correlated into 20 incidents with evidence and risk.",
                    ],
                    [
                        "Dashboard",
                        "Eight verified Streamlit workspaces with no application-level render exceptions.",
                    ],
                    [
                        "Quality",
                        "Six tests passed; Ruff linting passed; all dashboard pages smoke-tested.",
                    ],
                ],
                [43 * mm, 133 * mm],
            ),
            Spacer(1, 5 * mm),
            callout(
                "Important academic warning",
                "The synthetic demonstration is intentionally easy to separate and currently produces "
                "perfect held-out demo metrics. These values validate software behavior only. Final report "
                "claims must be regenerated from the selected TON_IoT train/test data.",
                LIGHT_BLUE,
            ),
            p("Run the working dashboard", "h2"),
            Preformatted(
                'cd "D:\\Semester Workflow\\SEM 7\\Major Project\\Major"\n'
                "Set-ExecutionPolicy -Scope Process Bypass\n"
                ".\\scripts\\run_dashboard.ps1\n\n"
                "# Then open: http://localhost:8501",
                S["code"],
            ),
            p("Rebuild everything on another machine", "h2"),
            Preformatted(
                "py -3.12 -m venv .venv\n"
                '.\\.venv\\Scripts\\python.exe -m pip install -e ".[dev]"\n'
                ".\\.venv\\Scripts\\python.exe -m iot_ai_ids.cli demo\n"
                ".\\.venv\\Scripts\\python.exe -m streamlit run app\\dashboard.py",
                S["code"],
            ),
            PageBreak(),
        ]
    )

    story.extend(
        [
            p("3. Repository and module structure", "h1"),
            p(
                "The package separates collection, normalization, detection, storage, correlation, response, "
                "and presentation. This separation is the main reason CSV replay can later be replaced by a "
                "network sensor without rebuilding the application.",
            ),
            Preformatted(
                "Major/\n"
                "|-- app/dashboard.py              # SOC interface\n"
                "|-- src/iot_ai_ids/\n"
                "|   |-- connectors/               # Source adapters\n"
                "|   |-- normalization.py          # Stable event schema\n"
                "|   |-- detection/rules.py        # YAML rule engine\n"
                "|   |-- detection/ml.py           # RF and Isolation Forest\n"
                "|   |-- risk.py                   # 0-100 fusion\n"
                "|   |-- incidents.py              # Alert correlation\n"
                "|   |-- response.py               # Simulated playbooks\n"
                "|   |-- storage.py                # DuckDB repository\n"
                "|   `-- pipeline.py               # End-to-end orchestration\n"
                "|-- rules/network_rules.yml\n"
                "|-- tests/\n"
                "|-- docs/\n"
                "|-- data/\n"
                "|-- models/\n"
                "`-- scripts/",
                S["code"],
            ),
            p("Core design rules", "h2"),
            *numbered(
                [
                    "A connector reads source-specific data but does not perform detection.",
                    "The normalizer maps every source into the same internal event schema.",
                    "Rules and models consume normalized records only.",
                    "Every alert retains a plain-language explanation and machine-readable evidence.",
                    "Incidents group related alerts by asset and time rather than treating every score as a case.",
                    "The dashboard invokes services and reads stored evidence; it does not contain detection logic.",
                    "Response remains approval-gated and simulated until a separately authorized lab phase.",
                ]
            ),
            callout(
                "Reuse from ThreatLens",
                "Carry forward modular separation, score normalization, regression scenarios, structured "
                "prediction results, latency reporting, and local-first operation. Do not reuse phishing "
                "features, datasets, claims, screenshots, or metrics.",
            ),
            PageBreak(),
        ]
    )

    story.extend(
        [
            p("4. Ingestion, normalization, and storage process", "h1"),
            p("Step-by-step event lifecycle", "h2"),
            *numbered(
                [
                    "The CSV connector checks the file type and confirms it can read the source.",
                    "The normalizer accepts common aliases such as srcip, src_ip, sport, dport, proto, and ts.",
                    "Missing identity is derived from source IP, while a stable asset ID is generated from device identity.",
                    "Timestamp, ports, packet counts, byte counts, protocol, service, and connection state are standardized.",
                    "Dataset labels are stored only as ground truth; they are never part of the model feature list.",
                    "The original row is retained as JSON for traceability.",
                    "Normalized events and inferred assets are upserted into DuckDB.",
                ]
            ),
            p("Normalized event fields", "h2"),
            table(
                ["Group", "Fields", "Purpose"],
                [
                    [
                        "Identity",
                        "event_id, asset_id, device_id",
                        "Keep event and device identity stable.",
                    ],
                    [
                        "Time/source",
                        "timestamp, ingested_at, source_name, collection_mode",
                        "Track event origin and collection path.",
                    ],
                    [
                        "Network",
                        "src/dst IP and port, protocol, service",
                        "Represent the communication endpoints.",
                    ],
                    [
                        "Behavior",
                        "duration, packets, bytes_in, bytes_out, connection_state",
                        "Supply rule and model features.",
                    ],
                    [
                        "Evaluation",
                        "ground_truth_label, ground_truth_attack_type",
                        "Train and evaluate only; forbidden as inference features.",
                    ],
                    [
                        "Traceability",
                        "raw_record_id, raw_json",
                        "Allow investigation of the original source row.",
                    ],
                ],
                [28 * mm, 69 * mm, 79 * mm],
            ),
            p("Main database tables", "h2"),
            table(
                ["Table", "What it stores"],
                [
                    [
                        "assets",
                        "Device identity, type, IP, zone, site, criticality, and payment capability.",
                    ],
                    ["events", "Normalized immutable-style telemetry records."],
                    [
                        "alerts",
                        "Detector output, confidence, severity, risk, explanation, and evidence.",
                    ],
                    ["incidents", "Asset-centric correlated investigations and workflow status."],
                    ["incident_alerts", "Links each incident back to its contributing alerts."],
                    ["actions", "Approved response simulations and complete results."],
                    [
                        "model_runs",
                        "Training time, version, row count, feature count, and metrics.",
                    ],
                ],
                [35 * mm, 141 * mm],
            ),
            PageBreak(),
        ]
    )

    story.extend(
        [
            p("5. Detection, scoring, and incident process", "h1"),
            p("Rule detection", "h2"),
            table(
                ["Rule", "Default behavior", "Reason"],
                [
                    [
                        "High connection rate",
                        "More than 18 events from one source in 60 seconds",
                        "Find burst or flood behavior.",
                    ],
                    [
                        "Possible port sweep",
                        "More than 12 destination ports in 120 seconds",
                        "Find service discovery and scanning.",
                    ],
                    [
                        "Abnormal outbound volume",
                        "More than 500,000 outbound bytes in one flow",
                        "Find possible extraction or misuse.",
                    ],
                    [
                        "Insecure management",
                        "Destination port 23 or 2323",
                        "Flag Telnet outside the expected baseline.",
                    ],
                ],
                [45 * mm, 75 * mm, 56 * mm],
                header_color=TEAL,
            ),
            p("Learned detection", "h2"),
            *bullets(
                [
                    "Random Forest estimates benign versus attack probability.",
                    "A secondary Random Forest predicts attack type when enough classes and examples exist.",
                    "Isolation Forest learns benign records and returns a normalized anomaly score.",
                    "Numeric inputs include ports, duration, packets, and directional bytes.",
                    "Categorical inputs include protocol, service, and connection state.",
                ]
            ),
            p("Risk calculation", "h2"),
            callout(
                "Risk formula",
                "risk = 100 x (0.45 x attack probability + 0.30 x anomaly score + "
                "0.25 x rule severity score). Each input is clamped to the range 0 to 1.",
                LIGHT_BLUE,
            ),
            Spacer(1, 4 * mm),
            table(
                ["Risk", "Severity", "Current response"],
                [
                    ["0-39", "Low", "Monitor and preserve evidence."],
                    ["40-59", "Medium", "Investigate the device."],
                    ["60-79", "High", "Recommend a network block."],
                    ["80-100", "Critical", "Recommend device isolation."],
                ],
                [27 * mm, 38 * mm, 111 * mm],
                header_color=RED,
            ),
            p("Incident correlation", "h2"),
            p(
                "Alerts are sorted by asset and time. Alerts for the same asset are grouped while the time "
                "gap remains within five minutes. An incident retains the highest risk, detector evidence, "
                "affected IP, summary, status, alert count, and links to all contributing alerts.",
            ),
            PageBreak(),
        ]
    )

    story.extend(
        [
            p("6. Dashboard and analyst workflow", "h1"),
            p(
                "The interface is organized around the analyst's investigation sequence rather than around "
                "models. A detector is useful only when its evidence can be prioritized and acted on.",
            ),
            table(
                ["Workspace", "What the analyst can do"],
                [
                    [
                        "SOC Overview",
                        "Review event volume, alert severity, open incidents, critical cases, and asset risk.",
                    ],
                    [
                        "Incident Queue",
                        "Filter incidents, open evidence, review risk, change status, and approve a simulation.",
                    ],
                    [
                        "Alert Queue",
                        "Compare rule, classifier, and anomaly output before correlation.",
                    ],
                    [
                        "Event Explorer",
                        "Filter normalized telemetry by device, protocol, and evaluation label.",
                    ],
                    [
                        "Asset Inventory",
                        "Review stable identities, type, IP, zone, criticality, and maximum observed risk.",
                    ],
                    [
                        "Replay Lab",
                        "Step chronologically through stored telemetry as a bridge to later live ingestion.",
                    ],
                    [
                        "Detection Health",
                        "Review precision, recall, F1, false-positive rate, confusion matrix, and detector coverage.",
                    ],
                    ["Response Log", "Audit every analyst-approved simulated response and result."],
                ],
                [42 * mm, 134 * mm],
            ),
            p("Incident handling process", "h2"),
            *numbered(
                [
                    "Open the highest-risk new incident.",
                    "Confirm the affected asset, IP, time range, and device criticality.",
                    "Read the rule and model explanations instead of relying on risk alone.",
                    "Inspect related events and determine whether the activity is expected.",
                    "Move the case to investigating, contained, or closed as appropriate.",
                    "Approve a simulated response only after evidence review.",
                    "Confirm the action appears in the response audit log.",
                ]
            ),
            callout(
                "Current response boundary",
                "The application records what would have happened. It does not send packets, block an IP, "
                "isolate a device, or call an external firewall.",
            ),
            PageBreak(),
        ]
    )

    story.extend(
        [
            p("7. Replace demo data with the TON_IoT research dataset", "h1"),
            p(
                "The built-in sample is for software verification. The next research milestone is an honest "
                "TON_IoT network-flow evaluation with frozen test data and documented preprocessing.",
            ),
            p("Exact dataset process", "h2"),
            *numbered(
                [
                    "Download the approved processed TON_IoT network train/test files and record source URLs, version, date, citation, license, and checksums.",
                    "Store original files in data/raw and never edit them directly.",
                    "Create a column inventory, missing-value report, label distribution, and attack-category distribution.",
                    "Map source columns into the normalized schema; add aliases without adding dataset-specific logic to detectors.",
                    "Audit for leakage: remove label, attack type, identifiers that encode labels, and post-event fields unavailable during inference.",
                    "Use the official train/test split. Fit imputers, encoders, thresholds, and models only on training data.",
                    "Begin with binary benign/attack classification; add multiclass attack type after the pipeline is stable.",
                    "Train Isolation Forest on benign training records and calibrate anomaly thresholds on validation data.",
                    "Report precision, recall, F1, false-positive rate, confusion matrix, per-class metrics, latency, and failure cases.",
                    "Freeze the final test results, model artifact, feature schema, rules, and configuration used in the report.",
                ]
            ),
            p("Recommended evaluation evidence", "h2"),
            table(
                ["Evidence", "What to preserve"],
                [
                    [
                        "Dataset card",
                        "Source, sample size, fields, labels, class distribution, limitations.",
                    ],
                    [
                        "Experiment record",
                        "Seed, split, preprocessing, features, hyperparameters, thresholds.",
                    ],
                    ["Model quality", "Binary and per-attack metrics with confusion matrices."],
                    [
                        "System quality",
                        "Ingestion throughput, inference latency, alert volume, incident count.",
                    ],
                    [
                        "Failure analysis",
                        "False positives, false negatives, unseen categories, and missing data behavior.",
                    ],
                ],
                [43 * mm, 133 * mm],
            ),
            callout(
                "Definition of success",
                "The result is defensible when another person can rebuild the environment, train from the "
                "same documented inputs, and reproduce the reported metrics without touching the test set.",
                LIGHT_BLUE,
            ),
            PageBreak(),
        ]
    )

    story.extend(
        [
            p("8. Live isolated attack-simulation phase", "h1"),
            p(
                "After dataset validation, replace CSV replay with a controlled lab. The lab should generate "
                "real network evidence while remaining isolated from campus, home, payment, and production networks.",
            ),
            p("Lab components", "h2"),
            *bullets(
                [
                    "An isolated virtual or physical network with no route to unauthorized targets.",
                    "Simulated IoT publishers such as vending telemetry, cameras, sensors, and an MQTT broker.",
                    "A Suricata sensor producing EVE JSON alerts, anomalies, flow records, and protocol metadata.",
                    "A future Suricata connector that follows the existing BaseConnector contract.",
                    "Controlled attack containers or test VMs with documented scenarios and stop conditions.",
                    "Gateway enforcement that remains disabled until response playbooks are separately approved.",
                ]
            ),
            p("Safe execution sequence", "h2"),
            *numbered(
                [
                    "Build normal device traffic and record a baseline first.",
                    "Verify sensor clock, event completeness, parser correctness, and device identity mapping.",
                    "Run one attack scenario at a time inside the isolated network.",
                    "Measure collection delay, detection delay, event loss, alert accuracy, and incident grouping.",
                    "Reset the lab and rerun each scenario to test reproducibility.",
                    "Store packet captures only when authorized and redact sensitive payloads.",
                    "Keep mitigation in recommendation or simulation mode during initial experiments.",
                ]
            ),
            table(
                ["Scenario", "Expected evidence", "Expected incident"],
                [
                    [
                        "Port sweep",
                        "Many destination ports from one source",
                        "Reconnaissance or compromised device",
                    ],
                    [
                        "Traffic burst",
                        "High connection and packet rate",
                        "Possible denial-of-service behavior",
                    ],
                    [
                        "Outbound transfer",
                        "Unusual bytes to an unknown destination",
                        "Possible data extraction",
                    ],
                    [
                        "Repeated login failure",
                        "Rejected management connections",
                        "Credential attack",
                    ],
                ],
                [43 * mm, 70 * mm, 63 * mm],
            ),
            PageBreak(),
        ]
    )

    story.extend(
        [
            p("9. Future connection to a real vending machine", "h1"),
            p(
                "Treat a vending machine as a cyber-physical and possibly payment-connected asset. Begin with "
                "passive observation, then approved read-only management interfaces, and only much later consider "
                "a device-specific active scan during a maintenance window.",
            ),
            device_drawing(),
            p("Three collection modes", "h2"),
            table(
                ["Mode", "Method", "Risk level"],
                [
                    [
                        "Passive",
                        "Observe mirrored or gateway traffic; send nothing to the machine.",
                        "Preferred and lowest risk.",
                    ],
                    [
                        "Authenticated",
                        "Use a documented vendor API, MQTT, SNMP, syslog, or management interface.",
                        "Read-only and owner-approved.",
                    ],
                    [
                        "Active",
                        "Probe approved ports or checks using a device-specific profile.",
                        "Highest risk; lab-tested and maintenance-only.",
                    ],
                ],
                [31 * mm, 105 * mm, 40 * mm],
            ),
            p("Physical-device checklist", "h2"),
            *numbered(
                [
                    "Obtain written authorization from the owner and confirm vendor support conditions.",
                    "Inventory the vending controller, telemetry modem, management interface, and payment terminal as separate assets.",
                    "Use a spare machine or lab clone before approaching a production unit.",
                    "Passively observe normal traffic for several days and build a device-specific baseline.",
                    "Collect only necessary metadata, firmware state, certificates, logs, and health events.",
                    "Keep the payment terminal segmented and exclude card numbers, PIN data, and payment payloads.",
                    "Test any active scan profile on the spare unit with rate limits, timeout, stop conditions, and rollback.",
                    "Run production checks only during an approved maintenance window with the vendor or operator available.",
                    "Verify machine health after the check and preserve a complete audit trail.",
                ]
            ),
            PageBreak(),
        ]
    )

    story.extend(
        [
            p("10. Guarded AI-assisted mitigation", "h1"),
            p(
                "AI should be added after deterministic collection, detection, incidents, and response auditing are "
                "stable. Its first role is to reduce analyst workload, not to obtain independent control of devices.",
            ),
            p("Recommended AI progression", "h2"),
            *numbered(
                [
                    "Summarize an incident using only the alerts, events, asset context, and known playbooks attached to that incident.",
                    "Explain why the risk score is high and identify missing evidence or contradictory signals.",
                    "Rank only pre-approved playbooks such as monitor, investigate, restrict, block, or isolate.",
                    "Require human approval for every action that could change network or device state.",
                    "Pass the approved action through deterministic policy checks, allowlists, rate limits, and maintenance restrictions.",
                    "Execute through a supported gateway or vendor API, never through free-form generated commands.",
                    "Read back the resulting state, verify success, provide rollback, and record the complete audit event.",
                ]
            ),
            p("AI control boundary", "h2"),
            table(
                ["AI may", "AI must not"],
                [
                    ["Summarize evidence", "Invent evidence or hide uncertainty"],
                    [
                        "Recommend an allowlisted playbook",
                        "Generate unrestricted shell or firewall commands",
                    ],
                    ["Request analyst confirmation", "Bypass approval"],
                    ["Explain expected impact", "Directly access credentials"],
                    ["Compare post-action state", "Continue after a failed safety check"],
                ],
                [88 * mm, 88 * mm],
                header_color=ORANGE,
            ),
            callout(
                "Final enforcement principle",
                "AI proposes. Deterministic policy validates. A human approves. An allowlisted integration "
                "executes. IoT AI IDS verifies and audits the outcome.",
            ),
            PageBreak(),
        ]
    )

    story.extend(
        [
            p("11. Complete execution roadmap", "h1"),
            table(
                ["Phase", "Main work", "Exit condition"],
                [
                    [
                        "1. Local MVP",
                        "Replay, schema, storage, rules, ML, risk, incidents, dashboard, simulation.",
                        "Implemented and automated tests pass.",
                    ],
                    [
                        "2. TON_IoT research",
                        "Official train/test integration, leakage audit, calibration, final metrics.",
                        "Reproducible model and evaluation report.",
                    ],
                    [
                        "3. Live lab",
                        "IoT traffic, Suricata EVE ingestion, controlled attacks, latency tests.",
                        "Repeatable real-time findings in an isolated network.",
                    ],
                    [
                        "4. Physical pilot",
                        "Passive vending-machine monitoring and approved read-only checks.",
                        "Stable monitoring with no operational impact.",
                    ],
                    [
                        "5. Guarded response",
                        "Allowlisted gateway/vendor playbooks, approval, rollback, read-back.",
                        "Safe and auditable lab enforcement.",
                    ],
                    [
                        "6. AI assistance",
                        "Evidence-grounded summaries and ranked playbooks.",
                        "AI cannot bypass policy or approval.",
                    ],
                ],
                [29 * mm, 91 * mm, 56 * mm],
            ),
            p("Immediate next actions", "h2"),
            *numbered(
                [
                    "Open the dashboard and review all eight workspaces using the generated demo.",
                    "Choose the exact TON_IoT processed network train/test files and document their provenance.",
                    "Create the data profile and confirm the normalizer mapping against real columns.",
                    "Add separate train and final-test commands so model development cannot accidentally touch test data.",
                    "Calibrate rule and ML thresholds on training/validation data and record false-positive tradeoffs.",
                    "Generate final charts, confusion matrices, latency results, and failure analysis for the report.",
                    "Only after the research baseline is frozen, create the isolated Suricata and IoT simulation lab.",
                ]
            ),
            p("Definition of final project completion", "h2"),
            *bullets(
                [
                    "A reproducible pipeline accepts research and live-lab events through the same schema.",
                    "Every detection is explainable and traceable to source evidence.",
                    "Incidents support a complete analyst workflow and audited response decision.",
                    "Reported metrics come from frozen, documented test data rather than the synthetic demo.",
                    "Physical-device activity remains authorized, device-specific, payment-aware, and operationally safe.",
                    "AI is assistance only until deterministic enforcement and rollback have been validated.",
                ]
            ),
            PageBreak(),
        ]
    )

    story.extend(
        [
            p("12. Commands, references, and project files", "h1"),
            p("Useful commands", "h2"),
            Preformatted(
                "# Build the deterministic demo\n"
                ".\\.venv\\Scripts\\python.exe -m iot_ai_ids.cli demo\n\n"
                "# Process another labelled network CSV\n"
                ".\\.venv\\Scripts\\python.exe -m iot_ai_ids.cli run data\\raw\\flows.csv --retrain\n\n"
                "# View stored counts\n"
                ".\\.venv\\Scripts\\python.exe -m iot_ai_ids.cli status\n\n"
                "# Run automated verification\n"
                ".\\.venv\\Scripts\\python.exe -m pytest\n"
                ".\\.venv\\Scripts\\python.exe -m ruff check src tests app",
                S["code"],
            ),
            p("Key local files", "h2"),
            table(
                ["File", "Purpose"],
                [
                    [
                        "README.md",
                        "Installation, CLI, risk formula, dataset guidance, and safety boundary.",
                    ],
                    ["app/dashboard.py", "Complete Streamlit security operations interface."],
                    [
                        "src/iot_ai_ids/pipeline.py",
                        "End-to-end ingestion, detection, scoring, and correlation.",
                    ],
                    ["rules/network_rules.yml", "Readable behavioral rule definitions."],
                    ["docs/architecture.md", "Component boundaries and future connector plan."],
                    [
                        "docs/security-boundaries.md",
                        "Live device and response safety restrictions.",
                    ],
                    ["tests/", "Normalization, rules, risk, pipeline, and response verification."],
                ],
                [58 * mm, 118 * mm],
            ),
            p("External references", "h2"),
            *bullets(
                [
                    "TON_IoT dataset: https://research.unsw.edu.au/projects/toniot-datasets",
                    "NIST IoT capability baseline: https://csrc.nist.gov/pubs/ir/8259/a/final",
                    "NIST OT security guide: https://csrc.nist.gov/pubs/sp/800/82/r3/final",
                    "OCSF security schema: https://ocsf.io/",
                    "Sigma rule format: https://sigmahq.io/docs/basics/rules.html",
                    "Suricata EVE JSON: https://docs.suricata.io/en/latest/output/eve/eve-json-output.html",
                    "PCI DSS overview: https://www.pcisecuritystandards.org/standards/pci-dss/",
                ]
            ),
            Spacer(1, 5 * mm),
            HRFlowable(width="100%", thickness=0.6, color=BORDER),
            Spacer(1, 4 * mm),
            p(
                "This guide documents the current build and the intended progression. Update it whenever the "
                "dataset, feature schema, thresholds, model version, connector set, or response boundary changes.",
                "small",
            ),
        ]
    )
    return story


def main() -> None:
    OUTPUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    document = SimpleDocTemplate(
        str(OUTPUT_PATH),
        pagesize=A4,
        rightMargin=17 * mm,
        leftMargin=17 * mm,
        topMargin=20 * mm,
        bottomMargin=18 * mm,
        title="IoT AI IDS Complete Development Guide",
        author="IoT AI IDS Major Project",
        subject="IoT intrusion detection and SIEM development plan",
        creator="IoT AI IDS",
    )
    document.build(build_story(), onFirstPage=first_page, onLaterPages=later_pages)
    print(OUTPUT_PATH)


if __name__ == "__main__":
    main()
