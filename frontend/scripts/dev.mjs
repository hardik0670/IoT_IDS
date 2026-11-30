import { spawn } from 'node:child_process'
import { fileURLToPath } from 'node:url'
import path from 'node:path'

const frontend = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..')
const project = path.resolve(frontend, '..')
const python = process.platform === 'win32'
  ? path.join(project, '.venv', 'Scripts', 'python.exe')
  : path.join(project, '.venv', 'bin', 'python')
const vite = path.join(frontend, 'node_modules', 'vite', 'bin', 'vite.js')
const apiPort = process.env.IOT_IDS_BACKEND_PORT || '8000'

const children = [
  spawn(python, [
    '-m', 'uvicorn', 'iot_ai_ids.api:app', '--reload',
    '--reload-dir', path.join(project, 'src'), '--port', apiPort,
  ], { cwd: project, stdio: 'inherit' }),
  spawn(process.execPath, [vite], { cwd: frontend, stdio: 'inherit' }),
]

let stopping = false
function stop(code = 0) {
  if (stopping) return
  stopping = true
  for (const child of children) child.kill()
  setTimeout(() => process.exit(code), 250)
}

for (const child of children) {
  child.on('error', (error) => {
    console.error(error.message)
    stop(1)
  })
  child.on('exit', (code) => {
    if (!stopping && code) stop(code)
  })
}

process.on('SIGINT', () => stop())
process.on('SIGTERM', () => stop())
