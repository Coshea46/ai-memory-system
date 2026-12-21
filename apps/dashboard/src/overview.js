import {get} from './api.js'
import {button, card, chevron, el, header, icon, link, modal, note, poll, row, stack, time, title} from './ui.js'
import {outcomes} from './activity.js'

function guide() {
  modal('Getting Started',
    el('ol', 'steps',
      el('li', '', el('strong', '', 'Set up a service. '), 'Choose Mail in Services. Sign in with the provider, check the verified address and choose what to import. Mail waits for you to start sync.'),
      el('li', '', el('strong', '', 'Connect an LLM. '), 'In AI Access, name the connection and save its credential in your MCP client. List tools to verify the connection without reading mail.'),
      el('li', '', el('strong', '', 'Choose what to share. '), 'Open the LLM’s Mail settings, select inboxes and choose a privacy level. You can require approval before each response.'),
      el('li', '', el('strong', '', 'Review access. '), 'Activity shows what Gateway shared. Cleanup removes local records. Neither action can recall a response already sent.')),
    row(link('services', 'set up a service', 'primary'), link('ai', 'manage AI access')))
}

function gettingStarted(fresh) {
  const section = el('section')
  function update(hidden) {
    const read = button('read the guide', guide, 'quiet', {id: 'guide'})
    const toggle = button(hidden ? 'show Getting Started' : 'hide', () => {
      localStorage.setItem('hideGuide', hidden ? 'no' : 'yes')
      update(!hidden)
    }, 'quiet')
    const actions = row(fresh && link('services', 'set up a service', 'primary'), read)
    // The illustration occupies the future walkthrough slot. No media is loaded.
    const illustration = el('div', {class: 'illustration', 'aria-hidden': 'true'},
      el('div', 'mock-nav', [1, 2, 3, 4].map(() => el('i'))),
      el('div', 'mock-main', el('i'), el('div', 'mock-cards', el('i'), el('i')), el('i'), el('i')),
      el('span', 'guide-mark', icon('book')))
    section.replaceChildren(hidden ? row(actions, toggle) : card(
      el('div', 'between', title('Getting Started'), toggle),
      el('div', 'tour', illustration,
        stack(el('div', '', el('h3', '', 'A quick tour of Memory System'),
          note('Set up a service, add an LLM and choose what it can see.')), actions))))
  }
  update(localStorage.getItem('hideGuide') === 'yes')
  return section
}

const pending = signal => get('activity?pending=true&limit=50', signal)
const recent = signal => get('activity?limit=5', signal)
export async function overview(ctx) {
  const attention = el('section')
  const services = el('section')
  const activity = el('section')
  const name = id => ctx.connections.find(item => item.id === id)?.label || 'LLM'
  function update(list, reviews, latest) {
    const tasks = list.flatMap(service => service.tasks)
    for (const review of reviews.activity) {
      tasks.push({text: 'Awaiting approval', item: name(review.integration_id), action: 'review',
        route: 'ai/' + review.integration_id + '/activity?request=' + review.id})
    }
    attention.hidden = !tasks.length
    attention.replaceChildren(title('Needs Attention'), el('div', 'list',
      tasks.map(task => link(task.route, [el('strong', '', task.text), note(task.item),
        el('span', 'action', task.action)], 'line'))))
    services.replaceChildren(title('Service Status'), el('div', 'list', list.map(service =>
      link(service.id, [row(icon(service.id), el('strong', '', service.title)),
        note(service.detail), service.state, chevron()], 'line service-row'))))
    // Only allowlisted metadata. Never render request text or disclosure snapshots here.
    const events = list.flatMap(service => service.events)
    for (const entry of latest.activity) {
      const service = list.find(item => item.id === entry.service)
      events.push({label: (service?.title || 'Request') + ' · ' + outcomes[entry.status],
        icon: service?.id || 'services', item: name(entry.integration_id), at: entry.updated_at,
        route: 'ai/' + entry.integration_id + '/activity?request=' + entry.id})
    }
    events.sort((a, b) => Date.parse(b.at) - Date.parse(a.at))
    activity.replaceChildren(title('Recent Activity'), events.length
      ? el('div', 'list', events.slice(0, 5).map(event => link(event.route,
        [row(icon(event.icon), el('strong', '', event.label)), note(event.item), time(event.at, true)], 'line')))
      : card(note('No activity yet. Syncs and LLM requests will appear here.')))
  }

  update(ctx.services, ...await Promise.all([pending(ctx.signal), recent(ctx.signal)]))
  poll(ctx.signal, 10000, async () => {
    const values = await Promise.all([Promise.all(ctx.services.map(s => s.load(ctx.signal))), pending(ctx.signal), recent(ctx.signal)])
    if (!ctx.signal.aborted && ![attention, services, activity].some(section => section.contains(document.activeElement))) update(...values)
  })
  return el('div', 'overview', header('Overview', 'See what’s running and what needs your attention.'),
    attention, gettingStarted(!ctx.services.some(service => service.configured)), services, activity)
}
