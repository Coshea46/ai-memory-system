import {stack, el, note, link, icon, header, chevron, plural} from './ui.js'

function setting(label, description, aliases, breadcrumb, route, focus) {
  return {label, description, aliases, breadcrumb, route, focus}
}

// Explicit projection. No inbox addresses, activity or message data in this registry.
export function registry(services, connections) {
  const entries = [
    setting('Add LLM', 'Connect an MCP client.', ['new assistant', 'connection', 'model'], 'AI Access', 'ai', 'add-llm'),
    setting('Getting Started', 'Read the setup guide.', ['help', 'walkthrough'], 'Overview', 'overview', 'guide'),
  ]
  for (const service of services) entries.push(...service.settings())
  for (const {id, name, label, revoked} of connections) {
    const route = 'ai/' + id
    const path = 'AI Access › ' + (label || name)
    entries.push(setting('Activity', 'Review requests and responses.', ['history', 'audit', 'shared'], path,
      route + '/activity', 'activity-filter'))
    if (revoked) continue
    entries.push(
      setting('Require approval', 'Review each proposed response before sharing.',
        ['ask first', 'approve', 'consent'], path, route, 'approval'),
      setting('Response retention', 'Choose how long to keep shared response text.',
        ['how long', 'metadata', 'storage', 'history', 'days'], path, route, 'retention'),
      setting('Connection settings', 'Change the name, icon or connection credential.',
        ['rotate', 'revoke', 'copy settings', 'logo', 'MCP'], path, route, 'options'),
    )
    for (const service of services) entries.push(...service.accessSettings(path, route))
  }
  return entries
}

export function mailSettings() {
  return [
    setting('Add inbox', 'Connect a Gmail or Outlook account.', ['inboxes', 'setup', 'microsoft', 'google'], 'Services › Mail', 'mail', 'add-inbox'),
    setting('Sync now', 'Check a connected inbox for new mail.', ['refresh', 'progress'], 'Services › Mail', 'mail', 'sync'),
    setting('Forget saved emails', 'Remove selected local records from an inbox.', ['cleanup', 'delete', 'remove'], 'Cleanup › Mail', 'cleanup/mail', 'cleanup-inbox'),
  ]
}
export function mailAccessSettings(path, route) {
  return [
    setting('Inbox permissions', 'Choose which inboxes this LLM can search.', ['permission', 'allow', 'grants', 'access'], path + ' › Mail', route + '/mail', 'grant'),
    setting('Privacy level', 'Limit what Mail can share.', ['tier', 'sensitivity', 'hide'], path + ' › Mail', route + '/mail', 'tier'),
    setting('Include summaries', 'Allow summaries at the selected privacy level.', ['summary'], path + ' › Mail', route + '/mail', 'summaries'),
  ]
}

const normal = text => text.toLowerCase().replace(/[^\p{L}\p{N}]+/gu, ' ').trim()

function distance(a, b) {
  if (Math.abs(a.length - b.length) > 2) return Infinity
  let previous = Array.from({length: b.length + 1}, (_, i) => i)
  for (const char of a) {
    const next = [previous[0] + 1]
    for (let i = 0; i < b.length; i++) {
      next.push(Math.min(next[i] + 1, previous[i + 1] + 1, previous[i] + Number(char !== b[i])))
    }
    previous = next
  }
  return previous[b.length]
}

export function rank(entries, query) {
  const text = normal(query)
  if (!text) return entries
  const terms = text.split(' ')
  function score(entry) {
    const label = normal(entry.label)
    if (label === text) return 0
    const words = label.split(' ')
    const aliases = entry.aliases.map(normal)
    const matches = candidates => terms.every(term => candidates.some(word => word.startsWith(term)))
    if (matches(words)) return 1
    if (aliases.includes(text)) return 2
    const searchable = [...words, ...aliases.flatMap(alias => alias.split(' ')), ...normal(entry.breadcrumb).split(' ')]
    if (matches(searchable)) return 3
    if (matches([...searchable, ...normal(entry.description).split(' ')])) return 4
    return terms.every(term => searchable.some(word =>
      term.length >= 4 && distance(term, word) <= (term.length >= 8 ? 2 : 1))) ? 5 : Infinity
  }
  return entries.map(entry => [score(entry), entry]).filter(([value]) => isFinite(value))
    .sort(([a], [b]) => a - b).map(([, entry]) => entry)
}

export function search(ctx) {
  const entries = registry(ctx.services, ctx.connections)
  const results = el('div', 'results')
  const count = el('p', {role: 'status', class: 'muted'})
  const input = el('input', {id: 'find', type: 'search', placeholder: 'Search settings',
    'aria-label': 'Search settings', maxlength: 120, autocomplete: 'off', oninput: update})
  function update() {
    const matches = rank(entries, input.value)
    count.textContent = matches.length ? plural(matches.length, 'setting') + ' found' : 'No settings found. Try a shorter phrase.'
    results.replaceChildren(...matches.map(item =>
      link(item.route + '?' + new URLSearchParams({focus: item.focus}),
        [el('div', '', el('h2', '', item.label), el('p', '', item.breadcrumb), note(item.description)), chevron()],
        'between result')))
  }
  update()
  return stack(header('Search', 'Find a setting without going through menus.'),
    el('label', 'finder', icon('search'), input), count, results,
    note('Results open the setting. Nothing changes until you edit it.'))
}
