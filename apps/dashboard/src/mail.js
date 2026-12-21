import {api, get, post, userError} from './api.js'
import {
  advanced, button, card, confirmAction, crumbs, el, form, header, inboxes, link, mailName, modal, note,
  notify, notifyAfterNavigation, option, plural, poll, row, stack, status, submit, time, title, toggle,
} from './ui.js'
import {mailAccessSettings, mailSettings} from './search.js'
import {cleanup} from './cleanup.js'

const phases = {
  pending: ['Setup needed', 'blue'],
  checking: ['Checking provider', 'blue'],
  processing: ['Processing', 'blue'],
  ready: ['Ready', 'green'],
  reconnect_required: ['Reconnect needed', 'pink'],
  failed: ['Check failed', 'pink'],
}
function phase(account) {
  if (account.status === 'reconnect_required') return phases.reconnect_required
  if (!account.activated_at) return phases.pending
  if (account.sync_phase === 'ready' && account.coverage === 'partial') return ['Partial results', 'blue']
  if (account.sync_phase === 'ready' && account.coverage === 'stale') return ['Stale results', 'pink']
  return phases[account.sync_phase] || ['Check status', 'blue']
}

const base = account => 'mail/accounts/' + account.id
const provider = item => item.provider === 'gmail' ? 'Gmail' : 'Outlook'
const suffix = llm => llm ? '?from=' + llm.id : ''
const resume = (account, llm) => 'mail/import/' + account.id + suffix(llm)
const identity = account => mailName(account) === account.address ? account.address :
  mailName(account) + ' · ' + account.address

export const mail = {
  id: 'mail', title: 'Mail', cleanup, screen, load,
  settings: mailSettings, accessSettings: mailAccessSettings,
  access: mailAccess,
  accessSummary(llm) {
    return llm.account_ids.length ? status(inboxes(llm.account_ids.length) + ' allowed', 'green') : status('No access')
  },
}
async function load(signal) {
  let data
  try { data = await get('mail/accounts', signal) }
  catch (error) {
    if (signal.aborted || [401, 403].includes(error.status)) throw error
    return {...mail, offline: true, state: status('Unavailable', 'pink'), detail: 'Check the Mail service',
      active: [], accounts: [], events: [], tasks: [], settings: () => [], accessSettings: () => []}
  }
  const {accounts, pending_cleanups: pending = []} = data
  const active = accounts.filter(item => item.activated_at)
  const configured = active.length > 0
  const tasks = []
  for (const account of accounts) {
    const item = mailName(account)
    if (pending.includes(account.id)) tasks.push({text: 'Cleanup unconfirmed', item, action: 'retry cleanup', route: 'cleanup/mail/' + account.id})
    if (account.status === 'reconnect_required') {
      tasks.push({text: 'Reconnect needed', item, action: 'open inbox', route: 'mail?focus=action-' + account.id})
    } else if (!account.activated_at) {
      tasks.push({text: 'Finish Mail setup', item, action: 'resume setup', route: resume(account)})
    } else if (account.sync_phase === 'failed') {
      tasks.push({text: 'Sync failed', item, action: 'open inbox', route: 'mail?focus=action-' + account.id})
    }
  }
  const events = active.filter(item => item.last_success_at).map(item => ({
    icon: 'sync', label: 'Inbox checked', item: mailName(item), at: item.last_success_at, route: 'mail',
  }))
  const detail = configured ? inboxes(active.length) + ' connected' : accounts.length ? 'Finish connecting an inbox' : 'Connect Gmail or Outlook'
  const issue = active.find(a => phase(a)[1] === 'pink') || active.find(a => phase(a)[1] !== 'green')
  const state = !configured ? status(...phases.pending) : issue ? status(...phase(issue)) :
    data.worker !== 'ready' ? status('Worker unavailable', 'pink') : status(...phases.ready)
  return {...mail, ...data, active, pending, tasks, events, configured, detail, state,
    settings: () => mailSettings().filter(entry => configured || entry.focus === 'add-inbox'),
    accessSettings: configured ? mailAccessSettings : () => [],
  }
}

async function authorize(path, data, llm) {
  const {authorization_url} = await post(path, data)
  const url = new URL(authorization_url)
  if (url.protocol !== 'https:') throw userError('The provider returned an insecure sign-in address.')
  if (llm) sessionStorage.setItem('mailReturn', llm.id)
  else sessionStorage.removeItem('mailReturn')
  location.assign(url.href)
}

function connect(service, llm) {
  const label = el('input', {type: 'text', maxlength: 128, placeholder: 'For example, Personal'})
  const start = registration => authorize('mail/connect', {
    registration: registration.id, ...(label.value.trim() ? {display_name: label.value.trim()} : {}),
  }, llm)
  const registrations = service.registrations
  return card(title('Choose a provider'),
    note('Select an account on Google’s or Microsoft’s sign-in page. Access is read-only. You’ll decide what to import when you return.'),
    registrations.length > 0 ? stack(
      el('label', 'field', 'Inbox label (optional)', label),
      row(registrations.map((registration, i) => button(
        'continue with ' + provider(registration) + ' · ' + (registration.label || registration.id),
        () => start(registration), 'outline', {id: i === 0 ? 'add-inbox' : null}))),
      registrations.filter(reg => reg.tenant).map(reg => note(reg.id + ' · Microsoft tenant ' + reg.tenant)))
      : el('p', {id: 'add-inbox', tabindex: -1}, 'No providers are configured. Add a read-only registration on the Mail host and reload this page.'))
}

function scope(ctx, account, from) {
  const returnKey = 'mailReturn:' + account.id
  const llm = from || ctx.connections.find(item => item.id === sessionStorage.getItem(returnKey) && !item.revoked)
  if (from) sessionStorage.setItem(returnKey, from.id)
  const date = el('input', {type: 'date', min: '1970-01-01', id: 'since', required: true, disabled: true,
    max: new Date().toISOString().slice(0, 10)})
  const field = el('label', {class: 'field', hidden: true}, 'First day to include (UTC)', date)
  const start = submit('start sync')
  start.disabled = true
  let mode
  const choice = (value, text, description) =>
    toggle(el('input', {type: 'radio', name: 'range', value, required: true, onchange: () => {
      mode = value
      field.hidden = date.disabled = mode !== 'custom'
      start.disabled = false
    }}), text, description)
  return stack(crumbs(link('services', 'Services'), link('mail', 'Mail'), 'Import'),
    header('Choose what to import', 'Verified ' + provider(account) + ' account · ' + identity(account)),
    form(async () => {
      await api(base(account) + '/import', 'PUT', {mode, ...(mode === 'custom' ? {date: date.value} : {})})
      if (ctx.signal.aborted) return
      sessionStorage.removeItem(returnKey)
      notifyAfterNavigation('Sync started. No LLM access was granted.')
      location.hash = llm ? 'ai/' + llm.id + '/mail' : 'mail'
    },
    el('fieldset', 'card',
      el('legend', '', 'Import range'),
      choice('new', 'New mail only', 'Only emails received after you start sync. No existing emails will be imported.'),
      choice('last_30_days', 'Last 30 days', 'Include messages from the 30 days before you start sync and all new arrivals.'),
      choice('custom', 'Custom date', 'Include messages from midnight UTC on the selected day onwards.'),
      field),
    note('This is a one-time choice. Importing does not grant any LLM access.'),
    row(start, link('services', 'finish later', 'quiet'))))
}

function editLabel(ctx, account) {
  const input = el('input', {value: mailName(account), maxlength: 128, required: true, pattern: '.*\\S.*', autofocus: true})
  modal('Change inbox label', note(account.address), form(async () => {
    await api(base(account), 'PATCH', {display_name: input.value.trim()})
    await ctx.refresh()
  }, el('label', 'field', 'Inbox label', input), row(submit('save changes'))))
}

function progress(account) {
  const c = account.counts
  return stack(
    row(status(...phase(account)), el('span', '', 'Coverage · ' + account.coverage)),
    note(c.discovered + ' found · ' + c.fetched + ' fetched · ' + c.pending + ' pending · ' + c.searchable + ' searchable'),
    (c.failed || c.partial) ? note(c.failed + ' failed · ' + c.partial + ' partial') : null,
    el('p', '', 'Last successful check · ', time(account.last_success_at)),
    el('p', '', 'Next scheduled check · ', time(account.next_sync_at)),
    el('p', '', 'Import starts · ', time(account.since || account.activated_at)),
    note('A successful provider check can leave messages waiting for local processing. A manual sync resets the next check when accepted.'))
}

function progressDialog(account) {
  const body = el('div', '', progress(account))
  const dialog = modal('Sync progress', note(identity(account)), body)
  const controller = new AbortController()
  dialog.addEventListener('close', () => controller.abort(), {once: true})
  poll(controller.signal, 4000, async () => {
    const {accounts} = await get('mail/accounts', controller.signal)
    const updated = accounts.find(item => item.id === account.id)
    if (updated) body.replaceChildren(progress(updated))
  }, dialog)
}

function accountTable(ctx, service, llm) {
  const table = el('div', 'list inbox-table')
  function update(data) {
    const rows = data.accounts.map(account => {
      const id = 'action-' + account.id
      const checking = account.sync_phase === 'checking'
      const pending = !account.activated_at
      const reconnect = account.status === 'reconnect_required'
      const detail = () => progressDialog(account)
      const action = reconnect ? button('reconnect',
        () => authorize(base(account) + '/reconnect', {}, llm), 'danger', {id})
        : pending ? link(resume(account, llm), 'resume setup', '', {id})
          : checking ? button('view progress', detail, 'outline', {id})
            : button('sync now', async () => {
              const response = await post(base(account) + '/sync', {})
              notify(response.accepted ? 'Sync queued. The next check has been rescheduled.' : 'This inbox is already queued or syncing.')
              if (!ctx.signal.aborted) await ctx.refresh()
            }, 'sync-action', {id})
      const c = account.counts
      const label = account.display_name !== account.address && account.display_name
      const waiting = checking || account.sync_phase === 'processing' || c.pending > 0
      return el('div', 'inbox',
        el('div', '', el('strong', '', label || provider(account)), el('small', '', account.address),
          el('small', '', label ? provider(account) + ' · ' : null, button('change label', () => editLabel(ctx, account)))),
        el('div', '', status(...phase(account)), !pending && account.coverage !== 'complete' && el('small', '', 'Coverage · ' + account.coverage)),
        el('div', '', el('span', 'narrow', 'Last sync · '), time(account.last_success_at, true)),
        el('div', '', el('span', 'narrow', 'Searchable · '),
          el('span', '', pending ? '—' : !c.searchable && waiting ? 'Waiting for results' : plural(c.searchable, 'message')),
          !pending && waiting && el('small', '', c.fetched + ' fetched · ' + c.pending + ' pending')),
        el('div', '', action, !pending && !checking && el('small', '', button('view progress', detail))))
    })
    table.replaceChildren(el('div', 'inbox table-head',
      ['Account', 'Status', 'Last sync', 'Searchable', 'Actions'].map(text => el('strong', '', text))), ...rows)
  }
  update(service)
  poll(ctx.signal, 4000, async () => {
    if (table.contains(document.activeElement)) return
    const data = await load(ctx.signal)
    if (data.offline) throw userError('Mail status is unavailable. Progress may be out of date.')
    if (!ctx.signal.aborted && !table.contains(document.activeElement)) update(data)
  })
  return table
}

function screen(ctx, service, from) {
  if (service.offline) return stack(header('Mail unavailable', 'Check the private Mail service and try again.'), row(button('reload', ctx.refresh)))
  const llm = from || ctx.connections.find(item => item.id === ctx.params.get('from') && !item.revoked)
  const [, step, id] = ctx.route
  const account = service.accounts.find(account => account.id === id)
  if (step === 'import' && account && !account.activated_at && account.status !== 'reconnect_required') {
    return scope(ctx, account, llm)
  }
  const first = !service.configured
  const setup = first || step === 'add'
  return stack(
    crumbs(link('services', 'Services'), setup && !first ? link('mail', 'Mail') : 'Mail'),
    header(first ? 'Set up Mail' : setup ? 'Add inbox' : 'Inboxes',
      first ? 'Connect your first inbox and choose when sync begins.' : setup ? 'Connect another account to Mail.' :
        'Manage connected accounts and sync status.',
      !setup && link('mail/add' + suffix(llm), 'add inbox', 'primary', {id: 'add-inbox'})),
    llm && note('After setup you’ll return to ' + llm.name + ' without granting access.'),
    service.worker !== 'ready' && card(status('Mail worker needs setup', 'pink'),
      note('Install the local model assets and restart Mail on the host. Messages cannot become searchable until the worker is ready.')),
    service.accounts.length > 0 && step !== 'add' && el('div', {id: 'sync', tabindex: -1}, accountTable(ctx, service, llm)),
    setup && connect(service, llm),
    note('Mail is processed locally. New inboxes are private until you grant access.'),
    !setup && advanced(note('Read-only access · automatic checks'),
      note('Use sync now to check early. An accepted check resets the polling timer. View progress for the next scheduled check.'),
      row(link('cleanup/mail', 'manage saved emails'), link('ai', 'manage AI access'))))
}

const tiers = [
  ['Unflagged content only', 'Hide all flagged details. Unflagged text may still be shared.'],
  ['Routine details', 'Also allow low-sensitivity details like ordinary meeting times and deadlines.'],
  ['Personal details', 'Also allow names, contact details, private meetings and student or employee IDs.'],
  ['Sensitive details', 'Also allow health, financial, legal and other sensitive details, including government IDs.'],
]

async function revokeMail(ctx, llm) {
  await api('connections/' + llm.id + '/settings', 'PUT', {
    account_ids: [], tier: llm.tier, summaries: llm.summaries,
    approval: llm.approval, retention_days: llm.retention_days, expected_generation: llm.generation,
  })
  if (!ctx.signal.aborted) location.hash = 'ai/' + llm.id
}

function mailAccess(ctx, service, llm, settingsForm) {
  if (service.offline && llm.account_ids.length) return stack(
    header('Mail unavailable', 'Reload to check inboxes and grant access. You can still remove all Mail access for ' + llm.name + '.'),
    row(button('reload', ctx.refresh), button('remove Mail access', () =>
      confirmAction('Remove Mail access?', note('Remove access to every inbox for ' + llm.label + '. Other LLMs are unchanged.'),
        'remove access', () => revokeMail(ctx, llm)), 'danger')))
  if (!service.configured) return screen(ctx, service, llm)
  const path = 'ai/' + llm.id
  const boxes = service.active.map((account, index) => el('input', {
    type: 'checkbox', value: account.id, checked: llm.account_ids.includes(account.id), id: index ? null : 'grant',
  }))
  const detail = note(tiers[llm.tier][1])
  const tier = el('select', {id: 'tier', 'aria-label': 'Privacy level', onchange: () => {
    detail.textContent = tiers[tier.value][1]
    updateSummary()
  }}, tiers.map(([name], index) => option(index, name, llm.tier === index)))
  const summaries = el('input', {type: 'checkbox', id: 'summaries', checked: llm.summaries, onchange: updateSummary})
  const summary = note()
  function updateSummary() {
    summary.textContent = 'Tier ' + tier.value + ' · summaries ' + (summaries.checked ? 'on' : 'off')
  }
  updateSummary()
  const privacy = [
    card(title('Inboxes'), note('Only selected inboxes can be searched. Leave all unchecked for no Mail access.'),
      boxes.map((box, index) => toggle(box, identity(service.active[index])))),
    card(title('Privacy level'), tier, detail),
    advanced(summary,
      toggle(summaries, 'Include summaries', 'Summaries and their supporting passages must meet the same privacy level.'),
      el('h3', '', 'How privacy levels work'),
      note('Each level includes the previous levels. Examples follow the default Mail policy.'),
      tiers.map(([name, text], i) => el('p', '', el('strong', '', 'Tier ' + i + ' · ' + name + '. '), text)),
      note('Mail always withholds flagged passwords, verification codes, access keys, account numbers and links that grant access.'),
      row(button('reset privacy defaults', () => {
        tier.value = '0'
        detail.textContent = tiers[0][1]
        summaries.checked = false
        updateSummary()
      }))),
  ]
  return stack(el('div', 'between', crumbs(link('ai', 'AI Access'), link(path, llm.name), 'Mail'),
    link(path + '/activity/mail', 'Activity')), header('Mail Access', 'Choose what ' + llm.name + ' can see.'),
    settingsForm(privacy, () => ({
      account_ids: boxes.filter(box => box.checked).map(box => box.value),
      tier: Number(tier.value), summaries: summaries.checked,
    })))
}
