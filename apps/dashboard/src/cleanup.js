import {post} from './api.js'
import {button, card, confirmAction, crumbs, el, header, icon, link, mailName, note, notify,
  option, plural, row, stack, status, title} from './ui.js'

const unchanged = 'Gmail, Outlook and separately saved memories are unchanged. Nothing can recall a response already sent.'
const amount = count => plural(count, 'saved email')
const pageSize = 20

export async function cleanup(ctx, service) {
  const account = service.active.find(item => item.id === ctx.route[2]) || service.active[0]
  const path = 'mail/accounts/' + account.id
  const inbox = el('select', {id: 'cleanup-inbox', 'aria-label': 'Inbox',
    onchange: () => { location.hash = 'cleanup/mail/' + inbox.value }},
  service.active.map(item => option(item.id, item.display_name && item.display_name !== item.address ? mailName(item) + ' · ' + item.address : item.address, item === account)))
  const pane = el('div')
  const page = stack(crumbs(link('cleanup', 'Cleanup'), 'Mail'),
    header('Cleanup', 'Remove saved emails from Memory System.'),
    pane)

  async function remove(ids) {
    let result
    try {
      result = ids ? await post(path + '/cleanup', {message_ids: ids}) : await post(path + '/cleanup/reconcile')
    } catch (error) {
      if (ctx.signal.aborted) return
      if (error.status && error.status < 500 && error.code !== 'cleanup_pending') {
        await ctx.refresh()
        throw error
      }
      pending()
      return
    }
    if (ctx.signal.aborted) return
    await ctx.refresh()
    notify(amount(result.removed) + ' removed.')
  }

  function pending() {
    pane.replaceChildren(stack(row(inbox),
      card(status('Cleanup unconfirmed', 'pink'),
        note('Mail access for this inbox is paused. Retry the original selection to check whether removal finished.'),
        note(unchanged),
        row(button('retry cleanup', () => remove(null), 'danger')))))
  }
  if (service.pending.includes(account.id)) {
    pending()
    return page
  }

  let offset = 0
  let timer
  let generation = 0
  const filter = el('input', {type: 'search', placeholder: 'Filter saved emails', maxlength: 200, autocomplete: 'off',
    'aria-label': 'Filter saved emails by subject', oninput: () => {
      clearTimeout(timer)
      offset = 0
      generation++
      listing.replaceChildren(note('Filtering…'))
      review.replaceChildren()
      timer = setTimeout(() => load().catch(showError), 220)
    }})
  const listing = el('div', 'stack')
  const review = el('div', 'review')
  pane.replaceChildren(stack(row(inbox, el('label', 'finder', icon('search'), filter)),
    el('div', 'split cleanup', stack(title('Saved Emails'), listing), review)))

  function showError(error) {
    if (ctx.signal.aborted) return
    listing.replaceChildren(note(error.userMessage || 'Could not load this page of emails.'), button('retry', load))
  }
  async function load() {
    if (ctx.signal.aborted) return
    const current = ++generation
    const {messages, total} = await post(path + '/messages', {
      filter: filter.value, offset, limit: pageSize,
    }, ctx.signal)
    if (current !== generation || ctx.signal.aborted) return
    const selections = new Set()
    const items = messages.map(message => {
      const checkbox = el('input', {type: 'checkbox', onchange: () => {
        if (checkbox.checked) selections.add(message.id)
        else selections.delete(message.id)
        update()
      }})
      const description = message.subject || 'No visible subject'
      const source = {available: 'Available', removed: 'Removed', unconfirmed: 'Unconfirmed'}[message.source_state]
      return el('label', 'message', checkbox, el('span', '', description,
        message.processing_status !== 'complete' && el('small', '', message.processing_status)),
      el('span', 'muted', source), el('span', 'muted', message.sent_at
        ? new Date(message.sent_at).toLocaleDateString('en-GB', {day: 'numeric', month: 'short', year: 'numeric'}) : '—'))
    })
    function update() {
      const ids = [...selections]
      const count = amount(ids.length)
      review.replaceChildren(card(title('Review removal'),
        el('p', {role: 'status'}, count + ' selected'),
        note('Removes local excerpts, summaries and linked activity snapshots.'),
        note(unchanged),
        row(button('forget ' + count, () => confirmAction('Forget ' + count + '?',
          stack(el('p', '', 'Permanently remove ' + count + ' from ' + account.address + ' in Memory System.'), note(unchanged)),
          'confirm removal', () => remove(ids)), 'danger', {disabled: !ids.length}),
        ids.length ? button('cancel', load, 'quiet') : null)))
    }
    function go(direction) {
      return async () => {
        offset += direction * pageSize
        await load()
      }
    }
    listing.replaceChildren(messages.length
      ? el('div', 'list', el('div', 'message table-head', el('i'), ['Subject', 'Source', 'Sent'].map(label => el('span', '', label))), items)
      : note(filter.value ? 'No matching saved emails.' : 'No saved emails in this inbox.'),
    row(note(amount(total)), total > pageSize && button('previous', go(-1), '', {disabled: !offset}),
      total > pageSize && button('next', go(1), '', {disabled: offset + pageSize >= total})),
    total > pageSize ? note('Filtering or changing pages clears this selection.') : '')
    update()
  }
  await load().catch(showError)
  return page
}
