# Live device lab

The simulator records device actions in SQLite, and the IDS collects new journal entries about once per second. The dashboard refreshes when it receives a new batch. Lab mode uses `data/device-simulation.duckdb` for simulator telemetry.

## Run both locally

From the project folder, run `python run.py lab` on Windows or `python3 run.py lab` on Linux or Kali. The launcher builds the dashboard on first use and sets up the local feed automatically. Open the dashboard at `http://127.0.0.1:8000` and the device console at `http://127.0.0.1:8766`. Use `--port` or `--device-port` to change those ports.

## Start the machines from the shared folder

In Kali, double-click **Open IoT Machines** in `MajorProject-DeviceLab`. It starts GoGrab, Coffee Station, and Smart Home Hub and opens the device console at `http://127.0.0.1:8770`. The console uses the existing Kali journal and only needs Python 3.11+. Keep the launcher terminal open. Open the IDS dashboard on Windows at `http://127.0.0.1:8013`. The VirtualBox bridge forwards the authenticated feed and product controls to the Windows dashboard.

To regenerate the shortcut and device files on the host after a code change, run `python scripts/kali_launcher.py --export tmp/kali-launcher` from the project folder.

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

For **Open IoT Machines**, use the installed `scripts/device_lab/server.py` in `${XDG_DATA_HOME:-$HOME/.local/share}/iot-ids-presentation` and pass that folder's `data/raw/device-simulation.sqlite3` as the journal.

The button updates to **Pay ₹0**. Click it and show Water Bottle in the pickup tray. The console records the simulated payment and dispense in its journal. In the IDS, open **Alerts** and show **Vending payment mismatch** with expected ₹20 and received ₹0, then open the correlated incident.

GoGrab has unlimited inventory for all four products. Under **Investigation & Response → GoGrab product sales**, click **Pause sales** to make only the affected product show **Out of stock**. **Restore sales** immediately re-enables it. **Response log** records applied actions as `enforced`.

To demonstrate automatic containment, set `IOT_IDS_AUTO_PAUSE=1` in the IDS process environment before starting the dashboard. Two distinct mismatches on the same product then pause it automatically. **Restore sales** starts a fresh count. For a local `run.py lab` session, use `scripts/device_lab/server.py` and `--db data/raw/device-simulation.sqlite3` from the project root.

On Coffee Station and Smart Home Hub, try one normal action and one restricted action. Both appear in the device journal and the IDS Events view. The restricted actions produce denial alerts.

## Demonstrate failed operator sign-ins

Start the updated dashboard and device console. If using **Open IoT Machines**, refresh the launcher export and reopen the console so the updated script is installed. Check for **Device feed connected** in the dashboard.

In a second Kali terminal, go to the installed lab folder. Run the commands for each machine separately so you can show the dashboard after each one.

```bash
cd "${XDG_DATA_HOME:-$HOME/.local/share}/iot-ids-presentation"
for attempt in 1 2 3; do
  python3 scripts/device_lab/server.py --db data/raw/device-simulation.sqlite3 --replay-login-denial gograb
done
```

```bash
for attempt in 1 2 3; do
  python3 scripts/device_lab/server.py --db data/raw/device-simulation.sqlite3 --replay-login-denial coffee
done
```

If you started the device server manually from `scripts/device_lab`, use `python3 server.py` and `--db device-journal.sqlite3`, or pass the custom journal path you used to start it. For `python run.py lab`, use the commands from the project root and replace `python3` with `python` on Windows.

Each replay represents invalid operator credentials for the reserved demo source address `192.0.2.41`. It writes locally to the simulator journal. Three failures within one minute trigger a two-minute block for that machine. Run the command for that machine once more during the block to show `403` and the `login_attempt_blocked` event. The block expires automatically. Normal customer checkout and brewing remain available.

1. In **Events**, set **Source** to **Device logs** and search `192.0.2.41` to show `login_failed`, `login_source_blocked`, and the follow-up `login_attempt_blocked`.
2. In **Alerts**, find **Repeated failed operator logins** for **GoGrab** and **Coffee Station**. Both rows show the demo source IP. An older alert for the same device may share the same incident window, so use **Alerts** to show each detection by name.
3. In **Response log**, show `BLOCK_OPERATOR_LOGIN_IP` with mode `enforced`. This entry records the simulator's sign-in block. The general **Block Source IP** response still records a separate simulated firewall action.

## Sign in to GoGrab and Coffee Station from Kali

Start the updated `server.py` with `--operator-logins` to enable the two loopback addresses. This example uses the same device journal and authenticated feed as the console. Replace `KALI_LAB_IP` with the Kali adapter address used by the Windows dashboard, or omit `--feed-bind KALI_LAB_IP` if the dashboard runs on the same machine.

```bash
python3 server.py --db device-journal.sqlite3 --feed-bind KALI_LAB_IP --operator-logins
```

Set a demo username and password for each machine at the prompts. Accounts stay in memory for the life of this process. Neither usernames nor passwords are written to the device log. The dashboard uses a separate feed token. Both computers can read the same token from a private shared file. Pass its Kali path to `--feed-token-file` and set `IOT_DEVICE_FEED_TOKEN` from the same file on Windows.

| Machine | Loopback address | Command in a second terminal on the same Kali VM |
| --- | --- | --- |
| GoGrab | `127.0.0.2:8771` | `python3 server.py --operator-login 127.0.0.2` |
| Coffee Station | `127.0.0.3:8771` | `python3 server.py --operator-login 127.0.0.3` |

Run the command with the correct credentials to show a successful operator sign-in. For the failed-sign-in demo, add `--unusual-source` to the command. This uses `127.0.0.41` as the local client source instead of the expected `127.0.0.1`. The terminal prompts again after each rejection, so enter the command once and type five incorrect credential pairs at the prompts. The fifth consecutive failure triggers a two-minute sign-in lockout and ends the prompt. Signing in successfully before the threshold resets the count. The two machines count failures independently.

Check **Device feed connected** in the dashboard. Under **Events → Device logs**, search the destination IP to see accepted, rejected, and blocked sign-ins. The address pair shows the client IP and the machine's loopback IP. Under **Incidents**, find the critical **Five failed operator logins from an unusual IP** incident. Open **Response → Suggest mitigation** to recommend blocking the recorded source IP. Gemini supplies the explanation when available, and the rule-based fallback recommends the same action. The terminal client checks credentials in the simulator and grants no OS shell.

## Incident briefings and mitigation

On Windows, put `GEMINI_API_KEY=your_key_here` in `Major/.env`. The IDS reads the file when you request a suggestion. A server environment variable with the same name takes precedence. [Gemini API key documentation](https://ai.google.dev/gemini-api/docs/api-key)

Open an incident and click **Generate incident briefing** or **Suggest mitigation**. Both use the same incident analysis. For a payment mismatch, the IDS supplies the product, recorded and catalog amounts, whether the checkout was staged, the workspace mismatch count, and the current product control state. Raw logs, addresses, and record IDs stay local. [Gemini API terms](https://ai.google.dev/gemini-api/terms)

The IDS validates the suggested action and shows it alongside the relevant response control. An analyst can approve a GoGrab sales pause from the incident. The six general responses are simulated. The IDS uses its own findings for the briefing and recommendation when Gemini is unavailable. [Gemini structured outputs](https://ai.google.dev/gemini-api/docs/structured-output)

The local app allows up to eight Gemini requests per minute and 120 per day across all its models. It prefers Gemini 3.5 Flash-Lite and 3.1 Flash-Lite and uses reserve models when needed. Each analysis makes at most two attempts. Successful analyses are reused for 24 hours while the findings and relevant control state stay the same. A temporary fallback is reused for two minutes after an unsuccessful request. Google applies separate project-level limits, which other installations and apps can also consume. [Gemini rate limits](https://ai.google.dev/gemini-api/docs/rate-limits)
