import {api, get, post, userError} from './api.js'
import {avatar, customIcon} from './branding.js'
import {
  button, confirmAction, el, form, icon, inboxes, mailName, modal, note, notify, option,
  row, stack, status, submit, time,
} from './ui.js'

export function connectionStatus(connection) {
  if (connection.revoked) return status('Revoked', 'pink')
  return connection.last_seen ? status('Verified', 'green') : status('Not verified')
}

export const retentionLabel = days => days ? 'Response text for ' + days + (days === 1 ? ' day' : ' days') : 'Metadata only'
const base = llm => 'connections/' + llm.id

function setupHelp() {
  return el('details', '', el('summary', '', 'Setup Help'),
    stack(note('Use a client that can reach the private MCP address and send a bearer credential. Hosted clients can have different network and sign-in requirements. Keep the dashboard private.'),
      el('p', '', el('strong', '', 'Codex CLI. '),
        'In the MCP server section of your private config.toml, set url and use bearer_token_env_var to name a protected environment variable. Restart the client and check its MCP tools.'),
      el('p', '', el('strong', '', 'VS Code. '),
        'For editor-managed MCP servers, choose HTTP in your user profile. Configure an Authorization header with Bearer and a password input reference. The Copilot runtime may need an environment variable instead.'),
      note('Check your client version. With approval enabled, the client must retry the same tool with the approval reference. Returning to a hosted conversation is not automatic.')))
}

// The credential is available in this dialog only, never persisted by the dashboard.
function instructions({url, token, connection}) {
  const secret = token ? el('input', {type: 'password', readonly: true, autocomplete: 'off'}) : null
  if (secret) secret.value = token
  const verified = el('div')
  const update = item => verified.replaceChildren(row(connectionStatus(item),
    item.last_seen && note('Last seen · ', time(item.last_seen))))
  update(connection)
  const check = async () => {
    const response = await get('connections')
    const current = response.connections.find(item => item.id === connection.id)
    if (!current) throw userError('This connection is unavailable.')
    update(current)
    if (!current.last_seen && !current.revoked) notify('No authenticated MCP call yet. Start the client and list tools first.')
  }
  const copy = async () => {
    try { await navigator.clipboard.writeText(secret.value) }
    catch { throw userError('Clipboard access is unavailable. Reveal the credential and copy it manually.') }
    notify('Credential copied. Clear your clipboard after saving it.')
  }
  const dialog = modal('Connect ' + connection.name,
    note('Use Streamable HTTP. Save the bearer credential securely in this client only. Never put it in a URL or chat.'),
    el('label', 'field', 'MCP URL', el('input', {readonly: true, value: url})),
    secret && stack(el('label', 'field', 'Bearer credential', secret),
      row(button('copy credential', copy, 'outline'),
        button('show credential', event => {
          secret.type = secret.type === 'password' ? 'text' : 'password'
          event.currentTarget.textContent = secret.type === 'password' ? 'show credential' : 'hide credential'
        })),
      note('You can only see this credential here. If you lose it, rotate the credential.')),
    setupHelp(),
    note('Start your MCP client and list its tools to verify the connection without reading Mail.'),
    verified, row(button('check connection', check, 'outline'), button('done', () => dialog.close(), 'primary')))
  dialog.addEventListener('close', () => {
    if (secret) secret.value = ''
  })
  return dialog
}

function copyFields(ctx, target, destination) {
  const sources = ctx.connections.filter(item => !item.revoked && item.id !== target?.id)
  const preview = el('div', {class: 'copy-preview', 'aria-live': 'polite'})
  const select = el('select', {'aria-label': 'copy settings', required: !!target, onchange: update},
    option('', target ? 'Choose a source' : 'Start with no access'),
    sources.map(item => option(item.id, item.name + ' · ' + item.id.slice(-8))))
  function update() {
    const source = sources.find(item => item.id === select.value)
    if (!source) return preview.replaceChildren()
    const accounts = ctx.services.find(service => service.id === 'mail')?.accounts || []
    const labels = source.account_ids.map(id => accounts.find(account => account.id === id)).map(account =>
      (account ? [mailName(account), ...(mailName(account) === account.address ? [] : [account.address])].join(' · ') : 'Unavailable inbox'))
    preview.replaceChildren(
      el('strong', '', 'Copy from ' + source.label + ' to ' + (destination() || 'the new LLM')),
      note('Mail · ' + (labels.join(', ') || inboxes(0)) + ' · Tier ' + source.tier +
        ' · summaries ' + (source.summaries ? 'on' : 'off')),
      note('Approval ' + (source.approval ? 'on' : 'off') + ' · ' + retentionLabel(source.retention_days)),
      note('One independent copy. Credentials, icon, approvals and history stay separate.'))
  }
  return {select, update, fields: sources.length ? stack(
    el('label', 'field', 'copy settings', select), preview) : target ? note('Add another active LLM to copy settings from it.') : null}
}

export function editConnection(ctx, target) {
  let custom = target?.icon || null
  const name = el('input', {type: 'text', value: target?.name || '', maxlength: 80,
    placeholder: 'For example, Study assistant', required: true, pattern: '.*\\S.*', autofocus: true})
  const preview = el('div')
  const copy = copyFields(ctx, target, () => name.value.trim())
  const save = submit(target ? 'save changes' : 'create connection')
  function update() {
    preview.replaceChildren(avatar({name: name.value, icon: custom}))
    copy.update()
  }
  name.addEventListener('input', update)
  update()
  const icon = el('input', {type: 'file', accept: 'image/png,image/jpeg'})
  icon.addEventListener('change', async () => {
    if (!icon.files.length) return
    save.disabled = icon.disabled = true
    try {
      custom = await customIcon(icon.files[0])
      update()
    } catch (error) {
      icon.value = ''
      notify(error.userMessage || 'Cannot read this image.', true)
    } finally { save.disabled = icon.disabled = false }
  })
  const editor = form(async () => {
    const body = {name: name.value.trim(), icon: custom}
    if (target) {
      await api(base(target), 'PATCH', body)
      await ctx.refresh()
      return
    }
    if (copy.select.value) {
      body.copy_from = copy.select.value
      body.source_generation = ctx.connections.find(item => item.id === body.copy_from).generation
    }
    const created = await post('connections', body)
    if (ctx.signal.aborted) return
    instructions(created).addEventListener('close', () => {
      if (!ctx.signal.aborted) location.hash = 'ai/' + created.connection.id
    })
  },
  row(preview, el('label', 'field grow', 'Name', name)),
  el('details', '', el('summary', '', 'Custom Icon'),
    stack(el('label', 'field', 'Choose a PNG or JPEG up to 1 MB', icon),
      row(button('use automatic icon', () => { custom = null; icon.value = ''; update() })))),
  !target && note('New connections have no access unless you copy settings or grant it later.'),
  !target && copy.fields, row(save))
  modal(target ? 'Name and Icon' : 'Add LLM', editor)
}

function copySettings(ctx, target) {
  const {select, fields} = copyFields(ctx, target, () => target.label)
  const save = submit('copy settings')
  save.disabled = select.options.length < 2
  modal('Copy settings to ' + target.name,
    note('This replaces all settings for ' + target.label + '. A shorter retention period also removes older response text.'),
    form(async () => {
      await post(base(target) + '/copy', {
        copy_from: select.value,
        expected_generation: target.generation,
        source_generation: ctx.connections.find(item => item.id === select.value).generation,
      })
      await ctx.refresh()
      notify('Settings copied to ' + target.name + '.')
    }, fields, row(save)))
}

export function options(ctx, llm) {
  const menu = el('details', 'options')
  function item(label, action, cls = '') {
    return button(label, () => { menu.open = false; return action() }, cls)
  }
  menu.append(el('summary', {id: 'options', 'aria-label': 'more options'}, icon('more')),
    el('div', 'card menu',
      item('name and icon', () => editConnection(ctx, llm)),
      item('connection help', () => instructions({url: ctx.url, connection: llm}).addEventListener('close', () => { if (!ctx.signal.aborted) ctx.refresh() })),
      item('copy settings', () => copySettings(ctx, llm)),
      llm.managed && item('rotate credential', () =>
        confirmAction('Rotate credential?', note('The current credential for ' + llm.name + ' will stop working immediately.'),
          'rotate credential', async () => {
            const result = await post(base(llm) + '/rotate', {})
            if (!ctx.signal.aborted) instructions(result).addEventListener('close', () => { if (!ctx.signal.aborted) ctx.refresh() })
          })),
      item('revoke connection', () =>
        confirmAction('Revoke ' + llm.name + '?',
          note('This permanently disables the connection, clears its access and cancels pending approvals. Past requests remain in Activity.'),
          'revoke connection', async () => {
            await post(base(llm) + '/revoke', {})
            await ctx.refresh()
          }), 'pink')))
  menu.addEventListener('keydown', event => {
    if (event.key === 'Escape') {
      menu.open = false
      menu.firstChild.focus()
    }
  })
  document.addEventListener('click', event => {
    if (!menu.contains(event.target)) menu.open = false
  }, {signal: ctx.signal})
  return menu
}
