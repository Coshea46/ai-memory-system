import {api} from './api.js'
import {activity} from './activity.js'
import {avatar} from './branding.js'
import {connectionStatus, editConnection, options, retentionLabel} from './connection.js'
import {
  advanced, button, crumbs, el, form, header, icon, link, note, notify, option, row, serviceCard,
  stack, status, submit, time, title, toggle,
} from './ui.js'

function grid(ctx) {
  const tiles = ctx.connections.map(item => link('ai/' + item.id, [
    avatar(item), title(item.label), connectionStatus(item),
  ], 'card llm'))
  return stack(header('AI Access', 'Choose what each LLM can see.'),
    title('Your LLMs'), el('div', 'tiles', tiles, button([icon('plus'), 'add LLM'],
      () => editConnection(ctx), 'card llm add', {id: 'add-llm'})))
}

const settings = ({account_ids, tier, summaries, approval, retention_days}) =>
  ({account_ids, tier, summaries, approval, retention_days})

async function save(ctx, llm, updates) {
  await api('connections/' + llm.id + '/settings', 'PUT', {...settings(llm), ...updates, expected_generation: llm.generation})
  if (!ctx.signal.aborted) {
    await ctx.refresh()
    notify('Settings saved for ' + llm.name + '.')
  }
}

function preferences(ctx, llm) {
  const approval = el('input', {type: 'checkbox', id: 'approval', checked: llm.approval, onchange: update})
  const days = el('input', {id: 'days', type: 'number', min: 1, max: 365,
    value: llm.retention_days || 30, required: true, oninput: update})
  const field = el('label', 'field', 'Days to retain response text', days)
  const choices = [0, 7, 30, 90, 365]
  const retention = el('select', {id: 'retention', onchange: update},
    choices.map(n => option(n, retentionLabel(n), n === llm.retention_days)),
    option('custom', 'Custom number of days', !choices.includes(llm.retention_days)))
  const summary = note()
  const duration = () => retention.value === 'custom' ? days.valueAsNumber : Number(retention.value)
  function update() {
    field.hidden = days.disabled = retention.value !== 'custom'
    summary.textContent = (approval.checked ? 'Approval required' : 'Automatic reads') + ' · ' +
      (days.validity.valid ? retentionLabel(duration()) : 'Choose 1 to 365 days')
  }
  update()
  return form(() => save(ctx, llm, {approval: approval.checked, retention_days: duration()}),
    advanced(summary,
      toggle(approval, 'Require approval',
        'Review each filtered response for this LLM. The same client must retry within five minutes. Without approval, reads follow your saved grants automatically.'),
      el('label', 'field', 'Response retention', retention), field,
      note('Shortening retention also removes older response text. Extending it only affects future requests. Metadata stays for up to one year.'),
      row(submit('save changes'), button('reset to defaults', () => {
        approval.checked = false
        retention.value = '30'
        days.value = 30
        update()
      }, 'quiet'))))
}

export async function access(ctx) {
  const [, id, section] = ctx.route
  if (!id) return grid(ctx)
  const llm = ctx.connections.find(item => item.id === id)
  if (!llm) return stack(header('Connection unavailable'), row(link('ai', 'back to AI Access')))
  const service = ctx.services.find(item => item.id === section)
  const home = 'ai/' + llm.id
  if (service && !llm.revoked) {
    return service.access(ctx, service, llm, (controls, values) => form(
      () => save(ctx, llm, values()), controls,
      row(submit('save changes'), link(home, 'cancel', 'quiet'))))
  }
  const history = section === 'activity'
  const tab = (route, label, active) => link(route, label, '', {'aria-current': active ? 'page' : null})
  const details = llm.revoked ? note('This connection has been revoked. You can still review its Activity.') :
    stack(el('div', 'tiles', ctx.services.map(service => serviceCard(service, home + '/' + service.id,
      service.offline ? service.state : service.configured ? service.accessSummary(llm) : status('Setup needed', 'blue'),
      service.offline ? 'Check the service' : service.configured ? 'Manage access' : 'Start setup'))),
    preferences(ctx, llm))
  return stack(crumbs(link('ai', 'AI Access'), llm.label),
    el('div', 'between', row(avatar(llm), el('div', '',
      el('h1', {tabindex: -1}, llm.name), row(connectionStatus(llm),
        llm.last_seen && note('Last seen · ', time(llm.last_seen, true))))),
    !llm.revoked && options(ctx, llm)),
    el('nav', {class: 'tabs', 'aria-label': 'Connection'},
      tab(home, 'Services', !history), tab(home + '/activity', 'Activity', history)),
    history ? await activity(ctx, llm) : details)
}
