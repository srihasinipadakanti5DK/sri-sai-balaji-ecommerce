import react from '@vitejs/plugin-react'
import { defineConfig, loadEnv } from 'vite'

export function validateProductionApiUrl(rawUrl) {
  const value = typeof rawUrl === 'string' ? rawUrl.trim() : ''
  if (!value) {
    throw new Error(
      'Production build aborted: VITE_API_BASE_URL must be explicitly set to a valid HTTPS API URL.'
    )
  }
  let parsed
  try {
    parsed = new URL(value)
  } catch {
    throw new Error(`Production build aborted: VITE_API_BASE_URL is not a valid URL (${value}).`)
  }
  const host = parsed.hostname.toLowerCase()
  if (parsed.protocol !== 'https:') {
    throw new Error(
      `Production build aborted: VITE_API_BASE_URL must use https:// (received ${parsed.protocol}//).`
    )
  }
  if (host === 'localhost' || host === '127.0.0.1' || host === '0.0.0.0' || host === '::1' || host === '[::1]') {
    throw new Error(
      `Production build aborted: VITE_API_BASE_URL cannot point to localhost or loopback (${host}).`
    )
  }
  return value.replace(/\/+$/, '')
}

function productionApiUrlGuardPlugin() {
  let commandName = 'serve'
  let modeName = 'development'
  let viteApiUrl = ''

  return {
    name: 'shopease-production-api-url-guard',
    configResolved(config) {
      commandName = config.command
      modeName = config.mode
      const loaded = loadEnv(config.mode, config.envDir || process.cwd(), 'VITE_')
      viteApiUrl = (process.env.VITE_API_BASE_URL ?? loaded.VITE_API_BASE_URL ?? '').trim()
    },
    buildStart() {
      if (commandName === 'build' && modeName === 'production') {
        validateProductionApiUrl(viteApiUrl)
      }
    },
  }
}

// https://vite.dev/config/
export default defineConfig({
  plugins: [react(), productionApiUrlGuardPlugin()],
})
