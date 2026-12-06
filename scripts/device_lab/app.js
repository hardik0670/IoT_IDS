const stations = document.querySelectorAll('.station')
const tabs = document.querySelectorAll('[data-tab]')
const connection = document.getElementById('connection')
const result = document.getElementById('action-result')
const logList = document.getElementById('logs')
const allLogs = document.getElementById('all-logs')
const pay = document.getElementById('pay')
const controls = document.querySelectorAll('[data-action]')
const legacyCreditEvents = new Set(['credit_added', 'credit_refunded', 'purchase_denied'])
const text = (id, value) => { document.getElementById(id).textContent = value }
let active = 'gograb'
let snapshot
let busy = false
let lastJournal = ''

function renderJournal() {
  const device = snapshot.device_ids[active]
  const entries = snapshot.logs.filter((entry) => {
    const legacyCredit = legacyCreditEvents.has(entry.event_type) ||
      (entry.event_type === 'payment_status_checked' && entry.message.includes('credit available'))
    return !legacyCredit && (allLogs.checked || entry.device_id === device)
  })
  const signature = entries.map((entry) => entry.record_id).join(':')
  text('device-id', allLogs.checked ? 'All devices' : device)
  if (signature === lastJournal && logList.childElementCount) return
  lastJournal = signature
  const list = document.createDocumentFragment()
  for (const event of entries) {
    const row = document.createElement('li')
    const details = document.createElement('div')
    const time = document.createElement('time')
    const badge = document.createElement('span')
    const message = document.createElement('p')
    time.dateTime = event.timestamp
    time.textContent = new Date(event.timestamp).toLocaleTimeString()
    badge.className = event.outcome
    badge.textContent = event.origin === 'simulator_auto' ? 'automatic simulator' : event.outcome
    details.append(time, badge)
    const type = document.createElement('strong')
    type.textContent = allLogs.checked ? `${event.device_id} · ${event.event_type}` : event.event_type
    message.textContent = event.message
    row.append(details, type, message)
    list.append(row)
  }
  if (!entries.length) {
    const empty = document.createElement('li')
    empty.textContent = 'No recent events for this device.'
    list.append(empty)
  }
  logList.replaceChildren(list)
}

function render() {
  const { gograb, coffee, home } = snapshot.states
  const { checkout } = snapshot
  text('selected-product', checkout.product)
  pay.textContent = checkout.available ? `Pay ₹${checkout.amount_inr}` : 'Out of stock'
  pay.dataset.value = checkout.id
  text('pickup', gograb.dispensed || 'Tray empty')
  for (const button of document.querySelectorAll('.product')) {
    const slot = button.dataset.value
    button.setAttribute('aria-pressed', String(gograb.selected === slot))
  }
  text('recipe', coffee.recipe)
  text('water-reading', `${coffee.water} ml`)
  text('bean-reading', `${coffee.beans} g`)
  text('coffee-result', coffee.cup || 'Ready to brew')
  document.getElementById('water-level').value = coffee.water
  document.getElementById('bean-level').value = coffee.beans
  for (const button of document.querySelectorAll('.recipe-buttons button')) {
    button.setAttribute('aria-pressed', String(coffee.recipe === button.dataset.value))
  }
  text('light-status', home.light ? 'On' : 'Off')
  text('door-status', home.locked ? 'Locked' : 'Unlocked')
  text('temp-reading', `${home.temperature}°C`)
  document.getElementById('lamp').classList.toggle('lit', home.light)
  document.getElementById('lock-icon').classList.toggle('open', !home.locked)
  for (const button of document.querySelectorAll('[data-action="automatic_logs"]')) {
    const enabled = snapshot.automatic_logs[button.closest('.station').id]
    button.textContent = enabled ? 'Stop automatic logs' : 'Start automatic logs'
    button.dataset.value = enabled ? 'off' : 'on'
  }
  updateControls()
  renderJournal()
}

function updateControls() {
  for (const control of controls) {
    control.disabled = busy || !snapshot || (control === pay && !snapshot.checkout.available)
  }
}

function connectionStatus(online) {
  connection.classList.toggle('offline', !online)
  connection.textContent = online ? 'Device server online' : 'Device server unavailable'
}

async function refresh() {
  const response = await fetch('/api/state')
  if (!response.ok) throw new Error('Could not read device state.')
  snapshot = await response.json()
  render()
  connectionStatus(true)
}

async function requestAction(button) {
  if (busy || !snapshot) return
  busy = true
  updateControls()
  try {
    const action = button.dataset.action
    const device = active
    const value = action === 'temperature' ? document.getElementById('temperature').value : button.dataset.value
    const response = await fetch('/api/action', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ device, action, value }),
    })
    const payload = await response.json()
    result.textContent = payload.event?.message || payload.message || payload.error || 'No device response.'
    result.classList.toggle('denied', !response.ok)
    await refresh()
  } catch {
    result.textContent = 'The device server is unavailable.'
    result.classList.add('denied')
    connectionStatus(false)
  } finally {
    busy = false
    updateControls()
  }
}

for (const tab of tabs) {
  tab.addEventListener('click', () => {
    active = tab.dataset.tab
    for (const station of stations) station.hidden = station.id !== active
    for (const other of tabs) other.setAttribute('aria-pressed', String(other === tab))
    result.textContent = ''
    if (snapshot) renderJournal()
  })
}
controls.forEach((button) => {
  button.addEventListener('click', () => requestAction(button))
})
allLogs.addEventListener('change', () => { if (snapshot) renderJournal() })

async function poll() {
  try {
    if (!busy) await refresh()
  } catch {
    connectionStatus(false)
  } finally {
    window.setTimeout(poll, 1000)
  }
}
poll()
