# Live device lab

The simulator records device actions in SQLite, and the IDS collects new journal entries about once per second. The dashboard refreshes when it receives a new batch. Lab mode uses `data/device-simulation.duckdb` for simulator telemetry.

## Run both locally

From the project folder, run `python run.py lab` on Windows or `python3 run.py lab` on Linux or Kali. The launcher builds the dashboard on first use and sets up the local feed automatically. Open the dashboard at `http://127.0.0.1:8000` and the device console at `http://127.0.0.1:8766`. Use `--port` or `--device-port` to change those ports.

## Run the devices on Kali and the dashboard on another computer

Copy `scripts/device_lab` to Kali and open a terminal in that folder. The device server needs Python 3.11+ and uses the standard library. Use a private VM link and replace `KALI_LAB_IP` with the guest's address on that link. Enter a shared token of at least 16 ASCII characters without spaces.

```bash
read -rs 'IOT_DEVICE_FEED_TOKEN?Feed token: '
export IOT_DEVICE_FEED_TOKEN
python3 server.py --host KALI_LAB_IP
```

The `read -rs 'VARIABLE?prompt'` form is for Kali's default Zsh shell. In Bash use `read -rsp 'Feed token: ' IOT_DEVICE_FEED_TOKEN`. The server keeps its journal in `device-journal.sqlite3` in the current folder. Use `--db` to reuse a journal at another path.

On the dashboard computer, run this from the project folder and enter the same token when prompted. Use `python3` if that is your Python command.

```text
python run.py lab --device-url http://KALI_LAB_IP:8766
```

Use `http://127.0.0.1:8766` in `--device-url` if VirtualBox forwards that host port to the guest. Open the device URL and the dashboard side by side. Look for **Device feed connected** in the IDS header, then open **Events → Device logs**. The IDS retries dropped connections and resumes from its stored cursor.

## Stream automatic logs

In **GoGrab** or **Coffee Station**, click **Start automatic logs**. Each enabled machine generates a random heartbeat, status, or inventory/supply check every two to five seconds. The console and dashboard label these records as automatic simulator logs. The generator reads the machine's current state and creates routine telemetry without changing stock, credit, or supplies. Use **Stop automatic logs** to stop that device, or stop the server to stop both. The settings reset to off at server startup.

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
