# Live device lab

The simulator records device actions in SQLite, and the IDS collects new journal entries about once per second. The dashboard refreshes when it receives a new batch. Lab mode uses `data/device-simulation.duckdb` for simulator telemetry.

## Run both locally

From the project folder, run `python run.py lab` on Windows or `python3 run.py lab` on Linux or Kali. The launcher builds the dashboard on first use and sets up the local feed automatically. Open the dashboard at `http://127.0.0.1:8000` and the device console at `http://127.0.0.1:8766`. Use `--port` or `--device-port` to change those ports.

For the VirtualBox shared folder, double-click **Open IoT IDS Lab** in `MajorProject-DeviceLab`. It includes a prebuilt dashboard and keeps its database in the Kali home directory. The first launch installs Python dependencies and opens the IDS and GoGrab in the browser when ready. Keep the launcher terminal open while using the lab. To regenerate the shortcut and its hidden bundle on the host after a code change, run `python scripts/kali_launcher.py --export tmp/kali-launcher` from the project folder.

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

To demonstrate **Unauthorized configuration attempt**, use the local replay command in a Kali terminal. It writes a labeled denial to the same journal the device server reads.

```bash
python3 server.py --db device-journal.sqlite3 --replay-configuration-denial
```

| Device | Normal interaction | Restricted control | IDS result |
| --- | --- | --- | --- |
| GoGrab | Select Water Bottle and click **Pay ₹20** to dispense it. | Stage one ₹0 checkout in a Kali terminal, then click **Pay ₹0**. | **Vending payment mismatch** |
| Coffee Station | Select **Americano** and click **Brew coffee**. Water and beans decrease. | **Request heater override**. | **Coffee heater override denied** |
| Smart Home Hub | Toggle the light, set the thermostat, or toggle the owner lock. | **Request guest unlock**. | **Guest door unlock denied** |

For GoGrab, select Water Bottle and show the regular **Pay ₹20** button first. In a second Kali terminal in the device folder, stage the simulator scenario using the same journal as the running console:

```bash
python3 server.py --db "$HOME/device-journal.sqlite3" --stage-zero-price-water
```

The button updates to **Pay ₹0**. Click it and show Water Bottle in the pickup tray. The console records the simulated payment and dispense in its journal. In the IDS, open **Alerts** and show **Vending payment mismatch** with expected ₹20 and received ₹0, then open the correlated incident.

Under **Investigation & Response → GoGrab product sales**, you can pause sales after the first mismatch. To demonstrate automatic containment, leave sales enabled and repeat the scenario. After two distinct mismatched payments for Water Bottle, GoGrab shows **Out of stock** and refuses checkout even with stock in the slot. Other products are available. **Restore sales** re-enables that product and starts a fresh count. **Response log** records each applied pause and restore as `enforced`.

If Water Bottle is physically out of stock in the simulator, run `python3 server.py --db "$HOME/device-journal.sqlite3" --restock-water` in Kali. This refills inventory while keeping any sales pause in place. For a local `run.py lab` session, use `scripts/device_lab/server.py` and `--db data/raw/device-simulation.sqlite3` from the project root.

On Coffee Station and Smart Home Hub, try one normal action and one restricted action. Both appear in the device journal and the IDS Events view. The restricted actions produce denial alerts.

## Incident briefings and mitigation

On Windows, put `GEMINI_API_KEY=your_key_here` in `Major/.env`. The IDS reads the file when you request a suggestion. A server environment variable with the same name takes precedence. [Gemini API key documentation](https://ai.google.dev/gemini-api/docs/api-key)

Open an incident and click **Generate incident briefing** or **Suggest mitigation**. Both use the same incident analysis. For a payment mismatch, the IDS supplies the product, recorded and catalog amounts, whether the checkout was staged, the workspace mismatch count, and the current product control state. Raw logs, addresses, and record IDs stay local. [Gemini API terms](https://ai.google.dev/gemini-api/terms)

The IDS validates the suggested action and shows it alongside the relevant response control. An analyst can approve a GoGrab sales pause from the incident. The six general responses are simulated. The IDS uses its own findings for the briefing and recommendation when Gemini is unavailable. [Gemini structured outputs](https://ai.google.dev/gemini-api/docs/structured-output)

The local app allows up to eight Gemini requests per minute and 120 per day across all its models. It prefers Gemini 3.5 Flash-Lite and 3.1 Flash-Lite and uses reserve models when needed. Each analysis makes at most two attempts. Successful analyses are reused for 24 hours while the findings and relevant control state stay the same. A temporary fallback is reused for two minutes after an unsuccessful request. Google applies separate project-level limits, which other installations and apps can also consume. [Gemini rate limits](https://ai.google.dev/gemini-api/docs/rate-limits)
