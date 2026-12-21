// Build nodes directly. Provider text, LLM names and response snapshots always
// become text nodes. Only the caller chooses element names and attributes.
export function el(tag, attrs, ...children) {
  const node = document.createElement(tag)
  if (typeof attrs === 'string') node.className = attrs
  else for (const [key, val] of Object.entries(attrs || {})) {
    if (key.startsWith('on')) node.addEventListener(key.slice(2), val)
    else if (val != null && val !== false) node.setAttribute(key, val === true ? '' : val)
  }
  node.append(...children.flat(Infinity).filter(child => child != null && child !== false))
  return node
}

const paths = {
  overview: 'M3 10l9-8 9 8v10a1 1 0 0 1-1 1h-5v-8H9v8H4a1 1 0 0 1-1-1z',
  services: 'M2 7l10-5 10 5-10 5zM2 12l10 5 10-5M2 17l10 5 10-5',
  search: 'M18 10a8 8 0 1 1-16 0 8 8 0 0 1 16 0M16 16l6 6',
  ai: 'M5 5h14v14H5z M8 2v3m4-3v3m4-3v3M8 19v3m4-3v3m4-3v3M2 8h3m-3 4h3m-3 4h3M19 8h3m-3 4h3m-3 4h3',
  cleanup: 'M3 6h18M9 6V3h6v3M5 6l1 15h12l1-15M10 10v7m4-7v7',
  lock: 'M5 10h14v11H5zM8 10V7a4 4 0 1 1 8 0v3',
  mail: 'M4 4.5h16q2 0 2 2v11q0 2-2 2H4q-2 0-2-2v-11q0-2 2-2M2 6l10 8 10-8',
  right: 'M9 5l7 7-7 7',
  left: 'M15 5l-7 7 7 7',
  plus: 'M2 12a10 10 0 1 1 20 0 10 10 0 0 1-20 0M8 12h8M12 8v8',
  sync: 'M21 4v6h-6M3 20v-6h6M3.5 9A9 9 0 0 1 21 10M20.5 15A9 9 0 0 1 3 14',
  model: 'M14.6 5.5a2.6 2.6 0 1 1-5.2 0 2.6 2.6 0 0 1 5.2 0M7.6 18.5a2.6 2.6 0 1 1-5.2 0 2.6 2.6 0 0 1 5.2 0M21.6 18.5a2.6 2.6 0 1 1-5.2 0 2.6 2.6 0 0 1 5.2 0M6 16l5-8m2 0 5 8',
  more: 'M5 12h.1M12 12h.1M19 12h.1',
  close: 'M5 5l14 14M19 5 5 19',
  book: 'M12 5Q7 2 2 4v15q5-2 10 1 5-3 10-1V4q-5-2-10 1v15',
}

export function icon(name) {
  const svg = document.createElementNS('http://www.w3.org/2000/svg', 'svg')
  svg.setAttribute('viewBox', '0 0 24 24')
  svg.setAttribute('aria-hidden', 'true')
  const path = document.createElementNS(svg.namespaceURI, 'path')
  path.setAttribute('d', paths[name])
  svg.append(path)
  return svg
}

export const row = (...children) => el('div', 'row', children)
export const stack = (...children) => el('div', 'stack', children)
export const card = (...children) => el('section', 'card', children)
export const note = (...children) => el('p', 'muted', children)
export const title = text => el('h2', null, text)
export const status = (text, tone = '') => el('span', 'status ' + tone, text)
export const link = (route, text, cls = '', attrs = {}) =>
  el('a', {href: '#' + route, class: cls, ...attrs}, text)
export const button = (text, onclick, cls = '', attrs = {}) =>
  el('button', {type: 'button', class: cls, onclick: guarded(onclick), ...attrs}, text)
export const submit = (text, cls = 'primary') => el('button', {type: 'submit', class: cls}, text)
export const form = (onsubmit, ...children) =>
  el('form', {onsubmit: guarded(onsubmit), class: 'stack', autocomplete: 'off'}, children)
export const plural = (n, word, many = word + 's') => n.toLocaleString() + ' ' + (n === 1 ? word : many)
export const inboxes = n => plural(n, 'inbox', 'inboxes')
export const mailName = account => account.display_name || account.address
export const option = (value, label, selected = false) => el('option', {value, selected}, label)
export const toggle = (input, label, detail) =>
  el('label', 'toggle', input, el('span', '', label, detail && el('small', '', detail)))
export const chevron = () => el('span', 'chevron', icon('right'))

export function header(heading, subtitle, action) {
  return el('header', 'between', el('div', '', el('h1', {tabindex: -1}, heading),
    subtitle && note(subtitle)), action)
}

export function crumbs(...items) {
  return el('nav', {'aria-label': 'Breadcrumb', class: 'crumbs'},
    items.map((item, i) => [i ? el('span', {'aria-hidden': 'true'}, '/') : null, item]))
}

export function advanced(summary, ...children) {
  return el('details', 'card advanced',
    el('summary', 'between', el('div', '', el('h2', '', 'Advanced Settings'), summary), chevron()),
    stack(children))
}

export function serviceCard(service, route, state, detail) {
  return link(route, [
    el('div', 'between', el('span', 'badge', icon(service.id)), state),
    el('div', 'between', el('div', '', title(service.title), note(detail)), chevron()),
  ], 'card service-tile')
}

export function time(value, relative = false) {
  if (!value) return '—'
  const date = new Date(value)
  const full = date.toLocaleString('en-GB', {dateStyle: 'medium', timeStyle: 'medium'})
  const minutes = Math.max(0, Math.floor((Date.now() - date) / 60000))
  const label = minutes < 1 ? 'just now' : minutes < 60 ? minutes + ' min ago' :
    minutes < 1440 ? Math.floor(minutes / 60) + ' h ago' : date.toLocaleDateString('en-GB', {dateStyle: 'medium'})
  return el('time', {datetime: value, title: full, 'aria-label': full}, relative ? label : full)
}

let dismiss, nextNotice

export function notifyAfterNavigation(message) {
  nextNotice = message
}
export function clearNotice() {
  clearTimeout(dismiss)
  document.querySelector('#feedback').replaceChildren()
  if (nextNotice) notify(nextNotice)
  nextNotice = null
}

export function notify(message, problem = false) {
  clearTimeout(dismiss)
  const target = document.querySelector('dialog[open] .notice') || document.querySelector('#feedback')
  target.classList.toggle('problem', problem)
  target.replaceChildren(message)
  dismiss = setTimeout(() => target.replaceChildren(), problem ? 8500 : 3000)
}

function guarded(handler) {
  return async event => {
    event.preventDefault()
    const target = event.currentTarget
    const control = event.submitter || target
    if (target.getAttribute('aria-busy') === 'true') return
    target.setAttribute('aria-busy', 'true')
    control.setAttribute('aria-disabled', 'true')
    try { await handler(event) }
    catch (error) {
      if (error.name !== 'AbortError') notify(error.userMessage || 'Could not complete that action. Check your connection and try again.', true)
    } finally {
      target.removeAttribute('aria-busy')
      control.removeAttribute('aria-disabled')
    }
  }
}

export function modal(heading, ...children) {
  document.querySelector('dialog')?.close()
  const close = button(icon('close'), () => dialog.close(), 'icon-button', {'aria-label': 'close'})
  const dialog = el('dialog', {'aria-labelledby': 'dialog-title'},
    el('div', 'between', el('h2', {id: 'dialog-title'}, heading), close),
    el('div', 'stack', children),
    el('div', {class: 'notice', role: 'status'}))
  dialog.addEventListener('close', () => dialog.remove(), {once: true})
  document.body.append(dialog)
  dialog.showModal()
  return dialog
}

export function confirmAction(heading, description, label, action, cls = 'danger') {
  const dialog = modal(heading, description, row(
    button('cancel', () => dialog.close(), 'quiet'),
    button(label, async () => { await action(); dialog.close() }, cls)))
}

export function focusSetting(id) {
  const target = id === 'sync' ? document.querySelector('#sync .sync-action') || document.getElementById(id) : document.getElementById(id)
  if (!target) return
  const details = target.closest('details')
  if (details) details.open = true
  target.focus({preventScroll: true})
  target.scrollIntoView({block: 'center'})
}

// Stop background refresh when navigation retires this view.
export function poll(signal, interval, callback, dialog = null) {
  if (signal.aborted) return
  let pending = false
  const timer = setInterval(async () => {
    if (document.hidden || pending || document.querySelector('dialog[open]') !== dialog) return
    pending = true
    try { await callback() }
    catch (error) {
      if (!signal.aborted) notify(error.userMessage || 'Refresh failed. Displayed information may be out of date.', true)
    } finally { pending = false }
  }, interval)
  signal.addEventListener('abort', () => clearInterval(timer), {once: true})
}
