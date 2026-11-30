# Live device lab

Run the device simulator on Kali Linux and the existing React/FastAPI IDS on Windows. Open the device console and the IDS in two browser windows. The simulator records device actions in SQLite, and the IDS collects new journal entries over HTTP about once per second. The dashboard refreshes when it sees a new collection batch.

## 1. Connect Windows and Kali

Use a private VM link. With VirtualBox host-only networking, use the Kali address shown by `ip -br -4 addr`. For a NAT Network, add a TCP port-forward from Windows `127.0.0.1:8766` to the Kali NAT address on port `8766`. Use the Windows address for the desktop browser and IDS, and the Kali address for the server bind. [VirtualBox network documentation](https://docs.oracle.com/en/virtualization/virtualbox/7.2/user/networkingdetails.html)

Copy the entire `scripts/device_lab` folder to the guest through a VirtualBox shared folder or another private transfer. The device server uses Python 3.11+ and the standard library.

## 2. Start the devices on Kali

From the copied device folder, enter a shared token of at least 16 ASCII characters without spaces. Bind to the Kali address on the lab network.

```bash
read -rs 'IOT_DEVICE_FEED_TOKEN?Feed token: '
export IOT_DEVICE_FEED_TOKEN
python3 server.py --host KALI_LAB_IP --db "$HOME/.local/share/virtual-iot-lab/journal.sqlite3"
```

The `read -rs 'VARIABLE?prompt'` form is for Kali's default Zsh shell. In Bash use `read -rsp 'Feed token: ' IOT_DEVICE_FEED_TOKEN`. To run a preview entirely on Windows, omit `--host` and launch `python scripts/device_lab/server.py` from `Major` with the token set.

## 3. Start the IDS on Windows

From `Major`, set the device URL and the same token, then start the normal dashboard. If the guest is available through a VirtualBox loopback forward, use `http://127.0.0.1:8766`. With host-only networking, use `http://KALI_LAB_IP:8766`.

```powershell
$env:IOT_DEVICE_FEED_URL = 'http://127.0.0.1:8766'
$env:IOT_DEVICE_FEED_TOKEN = Read-Host 'Shared device feed token'
.\scripts\run_dashboard.ps1
```

Open the device URL and `http://localhost:5173` side by side. Look for **Device feed connected** in the IDS header. In **Events**, select **Device logs** as the source. Open **Alerts** or **Incidents** to inspect the results.

If another service is using port 8000, set `$env:IOT_IDS_BACKEND_PORT = '8011'` before starting the dashboard. If port 5173 is taken, set `$env:IOT_IDS_WEB_PORT = '5174'` and open `http://localhost:5174`.

When running two IDS instances, give the live dashboard its own DuckDB file by setting `$env:IOT_IDS_DATABASE_PATH = Join-Path (Get-Location) 'data/live-device-lab.duckdb'`. Kali's journal is replayed into the new database on its first connection.

The live feed uses the existing rule-based detection path for device logs. Network flow inputs use the existing network detection and machine learning pipeline. A dropped connection is retried automatically, and the IDS resumes from its stored cursor. The device state and journal persist at the SQLite path passed with `--db`.

## Demonstration sequence

| Device | Normal interaction | Restricted control | IDS result |
| --- | --- | --- | --- |
| GoGrab | Select Orange soda, add ₹50, and click **Dispense**. The stock drops by one and credit falls to ₹15. | **Request price change** in the guest service panel. | **Unauthorized configuration attempt** |
| Coffee Station | Select **Americano** and click **Brew coffee**. Water and beans decrease. | **Request heater override**. | **Coffee heater override denied** |
| Smart Home Hub | Toggle the light, set the thermostat, or toggle the owner lock. | **Request guest unlock**. | **Guest door unlock denied** |

Show one normal and one denied action per device. Both appear in the device journal and the IDS Events view. Only the restricted controls in the table create security alerts. The denials are produced by the virtual devices' own controls during the demonstration.

## Gemini mitigation plan

1. Add **Suggest mitigation** to the IDS incident drawer. The analyst requests a suggestion after reviewing the rule and event. FastAPI reads `GEMINI_API_KEY` and the configured model name from the server environment. [Gemini API key documentation](https://ai.google.dev/gemini-api/docs/api-key)
2. Send the device type, rule ID, event type, and a short sanitized summary. Keep raw device messages, client IP addresses, tokens, and credentials local. Confirm the applicable data-use terms before enabling the feature. [Gemini API terms](https://ai.google.dev/gemini-api/terms)
3. Request structured JSON with a short explanation, the cited event IDs, and an action from the existing IDS response allow-list. Validate the response and verify that the cited events belong to the incident before showing the proposal. Provide the existing rule-based recommendation if the API is unavailable. [Gemini structured outputs](https://ai.google.dev/gemini-api/docs/structured-output)
4. A separate analyst approval records the selected response through the existing simulated action workflow. Demonstrate this with the GoGrab incident and show the proposed action, the approval, and the resulting audit entry. Test the invalid-action, timeout, and missing-key paths with a mocked client before trying a key.

The current lab runs locally. Gemini is a planned extension.
