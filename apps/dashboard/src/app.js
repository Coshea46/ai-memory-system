import {get, callbackMessage} from './api.js'
import {el, icon, link, stack, row, note, header, button, notify, clearNotice, serviceCard, focusSetting} from './ui.js'
import {mail} from './mail.js'
import {overview} from './overview.js'
import {search} from './search.js'
import {access} from './access.js'

// Add a service once. The hubs, overview, access, filters and finder all use this list.
const definitions = [mail]
const menu = new Map([
  ['overview', 'Overview'], ['services', 'Services'], ['search', 'Search'],
  ['ai', 'AI Access'], ['cleanup', 'Cleanup'],
])
const main = document.querySelector('main')
const nav = document.querySelector('aside nav')
for (const [id, label] of menu) nav.append(link(id, [icon(id), el('span', '', label)]))
document.querySelector('.private').prepend(icon('lock'))
document.querySelector('.skip').addEventListener('click', event => {
  event.preventDefault()
  main.focus()
})

function hub(ctx, cleanup) {
  const available = ctx.services.filter(service => !cleanup || service.configured)
  return stack(
    header(cleanup ? 'Cleanup' : 'Services', cleanup
      ? 'Choose where to remove saved records.' : 'Set up and manage the services you use.'),
    available.length
      ? el('div', 'tiles', available.map(service =>
        serviceCard(service, (cleanup ? 'cleanup/' : '') + service.id, service.state, service.detail)))
      : ctx.services.some(service => service.offline) ? note('Service status is unavailable. Reload to check again.')
        : stack(note('Services appear here after setup.'), row(link('services', 'set up a service', 'primary'))))
}

async function page(ctx) {
  const [area, sub] = ctx.route
  if (area === 'overview') return overview(ctx)
  if (area === 'services') return hub(ctx, false)
  if (area === 'cleanup' && !sub) return hub(ctx, true)
  if (area === 'search') return search(ctx)
  if (area === 'ai') return access(ctx)
  const service = ctx.services.find(item => item.id === (area === 'cleanup' ? sub : area))
  if (!service) return header('Page unavailable', 'Use the main menu to choose a page.')
  if (area === 'cleanup' && service.configured) return service.cleanup(ctx, service)
  return service.screen(ctx, service)
}

let loading
async function render() {
  loading?.abort()
  loading = new AbortController()
  const {signal} = loading
  document.querySelector('dialog[open]')?.close()
  const [path, query] = (location.hash.slice(1) || 'overview').split('?')
  const route = path.split('/')
  const params = new URLSearchParams(query)
  const area = menu.has(route[0]) ? route[0] : 'services'
  for (const item of nav.children) {
    if (item.hash === '#' + area) item.setAttribute('aria-current', 'page')
    else item.removeAttribute('aria-current')
  }
  const wait = setTimeout(() => main.replaceChildren(el('p', {role: 'status'}, 'Loading…')), 250)
  signal.addEventListener('abort', () => clearTimeout(wait), {once: true})
  try {
    const [services, connections] = await Promise.all([
      Promise.all(definitions.map(service => service.load(signal))),
      get('connections', signal),
    ])
    const names = new Set()
    const duplicates = new Set()
    for (const {name} of connections.connections) {
      if (names.has(name)) duplicates.add(name)
      names.add(name)
    }
    for (const item of connections.connections) {
      item.label = duplicates.has(item.name) ? item.name + ' · ' + item.id.slice(-8) : item.name
    }
    const ctx = {route, params, signal, services, ...connections, refresh: render}
    const view = await page(ctx)
    if (signal.aborted) return
    main.replaceChildren(view)
    document.title = (main.querySelector('h1')?.textContent || menu.get(area)) + ' · Memory System'
    window.scrollTo(0, 0)
    main.querySelector('h1')?.focus({preventScroll: true})
    if (area === 'search') focusSetting('find')
    else if (params.has('focus')) focusSetting(params.get('focus'))
  } catch (error) {
    if (!signal.aborted) main.replaceChildren(stack(header('Dashboard unavailable',
      error.userMessage || 'Check the private Gateway connection and try again.'),
    row(button('reload', () => location.reload(), 'primary'))))
  } finally { clearTimeout(wait) }
}

// Only a return destination survives consent. The account, import state and
// permissions always come from Gateway, even after back navigation or reload.
const callback = new URLSearchParams(location.search)
if (callback.has('mail')) {
  const id = callback.get('account')
  const from = sessionStorage.getItem('mailReturn')
  sessionStorage.removeItem('mailReturn')
  const success = callback.get('mail') === 'connected'
  const path = success && id ? 'mail/import/' + encodeURIComponent(id) : 'mail'
  history.replaceState(null, '', '/#' + path + (from ? '?from=' + encodeURIComponent(from) : ''))
  if (!success) notify(callbackMessage(callback.get('mail')), true)
}
main.addEventListener('input', clearNotice)
window.addEventListener('hashchange', () => {
  clearNotice()
  render()
})
window.addEventListener('pagehide', () => {
  loading?.abort()
  document.querySelector('dialog[open]')?.close()
  main.replaceChildren()
})
window.addEventListener('pageshow', event => { if (event.persisted) render() })
render()
