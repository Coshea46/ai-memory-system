import {get, post, userError} from './api.js'
import {retentionLabel} from './connection.js'
import {button, el, icon, link, mailName, note, notify, option, plural, poll, row, stack, time, title} from './ui.js'

export const outcomes = {
  awaiting_approval: 'Awaiting approval', approved: 'Approved, awaiting retry',
  shared: 'Shared', denied: 'Denied', expired: 'Expired', blocked: 'Blocked',
  content_removed: 'Content removed', disconnected: 'Disconnected',
}
const actions = {mail_open: 'Open email', mail_search: 'Search Mail'}
const limit = 20

// Never reconstruct omitted text or render provider markup. The owner can
// expand the exact payload, including the opaque account and result references.
function readable(text) {
  return text.split(/(\[hidden\])/g).map(part => part === '[hidden]' ? el('mark', '', part) : part)
}

function mailContent(content) {
  const records = content.results || [content]
  return el('div', 'payload',
    el('div', 'snapshot',
      records.map(record => el('article', 'mail-result',
        el('h3', '', readable(record.subject || 'Subject hidden or unavailable')),
        el('small', '', record.sender || 'Sender hidden or unavailable', ' · ',
          record.sent_at ? time(record.sent_at) : 'Date hidden or unavailable'),
        record.source_state !== 'available' && el('small', '', 'Source · ' + record.source_state),
        record.preview && record.preview !== record.subject && el('p', '', readable(record.preview)),
        record.excerpts?.map(text => el('p', '', readable(text))),
        record.summaries?.length > 0 && el('div', '', el('strong', '', 'Summaries'),
          record.summaries.map(text => el('p', '', readable(text)))))),
      records.length === 0 && note('No results in this response.')),
    el('small', '', content.results ? records.length + ' of ' + plural(content.total, 'result') + ' · ' : '',
      'Coverage · ' + content.coverage, content.semantic === 'limited' && ' · limited semantic search',
      records.some(item => item.ref) && ' · result references included'))
}

function detail(ctx, item, decide) {
  const {settings, content, status} = item
  const review = status === 'awaiting_approval'
  const shared = status === 'shared'
  const service = ctx.services.find(service => service.id === item.service)
  const accounts = settings.account_ids.map(id => service?.accounts?.find(item => item.id === id))
  const names = accounts.map(account => account ? mailName(account) : 'Unavailable inbox')
  const payload = content ? el('details', 'exact',
    el('summary', '', 'exact response'),
    el('pre', {tabindex: 0, dir: 'ltr'}, JSON.stringify(content, null, 2))) : null
  return stack(
    title(shared ? 'What was shared' : review ? 'Proposed response' : outcomes[status]),
    el('div', 'metadata',
      note(actions[item.tool] || service?.title, ' · ', outcomes[status], ' · ', time(item.created_at)),
      note((names.join(', ') || 'No inbox access') + ' · Tier ' + settings.tier +
        ' · summaries ' + (settings.summaries ? 'on' : 'off')),
      note((settings.approval ? 'Approval required' : 'Automatic reads') + ' · ' + retentionLabel(settings.retention_days))),
    content && item.service === 'mail' && mailContent(content),
    item.cleanup_pending ? note('Response hidden while Mail cleanup is pending.') :
      payload || (shared && note('Response text was not retained or has expired.')),
    review && note('Approval only covers this response. The same client must retry by ', time(item.expires_at), '.'),
    status === 'approved' && note('Waiting for this client to retry before ', time(item.expires_at), '. No response has been shared yet.'),
    review && payload && row(button('approve', () => decide('approve'), 'primary'),
      button('deny', () => decide('deny'), 'danger')),
    el('small', '', 'Original prompt not provided.'))
}

export async function activity(ctx, llm) {
  const home = 'ai/' + llm.id + '/activity'
  const service = ctx.services.find(item => item.id === ctx.route[3])
  const path = home + (service ? '/' + service.id : '')
  const filter = el('select', {id: 'activity-filter', 'aria-label': 'Service filter', onchange: () => {
    location.hash = home + (filter.value ? '/' + filter.value : '')
  }}, option('', 'All services'), ctx.services.map(item => option(item.id, item.title, item === service)))
  const offset = Math.max(0, parseInt(ctx.params.get('offset'), 10) || 0)
  const listPath = path + '?offset=' + offset
  const requested = ctx.params.get('request')
  const list = el('div', 'requests')
  const pane = el('section', 'request-detail')
  const split = el('div', 'split activity' + (requested ? ' drill' : ''), list, pane)
  const narrow = matchMedia('(max-width: 760px)')
  const query = new URLSearchParams({integration_id: llm.id, limit, offset})
  if (service) query.set('service', service.id)
  let previous, selection, first, busy = false, generation = 0
  async function refresh() {
    const serial = ++generation
    const {activity, total} = await get('activity?' + query, ctx.signal)
    if (serial !== generation) return
    // Do not move an approval target when a new request arrives.
    if (!first && !narrow.matches) first = activity[0]?.id
    const current = requested || (narrow.matches ? null : first)
    const focused = document.activeElement
    const changes = JSON.stringify([activity, current])
    if (previous !== changes && (!list.contains(focused) || !current)) {
      previous = changes
      list.replaceChildren(...activity.map(item => link(listPath + '&request=' + item.id,
        [icon(item.service), el('div', '', el('strong', '', actions[item.tool] || 'Request'),
          el('small', '', time(item.created_at, true), ' · ', outcomes[item.status]))], 'request',
        {'aria-current': item.id === current ? 'true' : null})))
      if (!activity.length) list.append(note('No requests yet.'))
      if (total > limit) list.append(row(offset > 0 && link(path + '?offset=' + (offset - limit), 'previous'),
        offset + limit < total && link(path + '?offset=' + (offset + limit), 'next')))
    }
    if (!current) {
      selection = null
      pane.replaceChildren(note('Select a request to review it.'))
      return
    }
    if (!/^[a-zA-Z0-9_-]+$/.test(current)) throw userError('Unknown request.')
    const item = await get('activity/' + current, ctx.signal)
    if (item.integration_id !== llm.id || (service && item.service !== service.id)) throw userError('Unknown request.')
    const key = [item.id, item.status, item.updated_at, item.cleanup_pending, !!item.content].join('-')
    if (serial !== generation || selection === key || ctx.signal.aborted) return
    selection = key
    async function decide(decision) {
      if (busy) return
      busy = true
      try {
        await post('activity/' + item.id + '/' + decision)
      } finally {
        busy = false
        if (!ctx.signal.aborted) await refresh()
      }
    }
    pane.replaceChildren(link(listPath, [icon('left'), 'back to requests'], 'narrow'), detail(ctx, item, decide))
  }
  await refresh()
  const reload = async () => {
    if (busy) return
    try { await refresh() }
    catch (error) {
      if (!ctx.signal.aborted) {
        selection = null
        pane.replaceChildren(note('Reload to check the latest request status.'))
        notify(error.userMessage || 'Activity unavailable.', true)
      }
    }
  }
  narrow.addEventListener('change', reload, {signal: ctx.signal})
  poll(ctx.signal, 5000, reload)
  return stack(row(filter, button('refresh', reload, 'quiet')), split)
}
