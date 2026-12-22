// Never put request bodies, provider diagnostics or raw errors in the UI or logs.
const messages = {
  identity_mismatch: 'Choose the same account to reconnect, or add a separate inbox.',
  unsupported_tenant: 'This account is outside the configured Microsoft organisation.',
  authorization_failed: 'The provider did not authorise this inbox. Try connecting again.',
  invalid_state: 'This sign-in expired. Start again from Mail.',
  already_connected: 'That inbox is already connected. Open it in Mail to continue.',
  reconnect_required: 'Reconnect this account before continuing.',
  invalid_date: 'Choose a valid date no later than today in UTC.',
  no_pending_cleanup: 'There is no outstanding cleanup. Reload to check the saved messages.',
  unknown_message: 'The selection changed. Reload the list and choose the messages again.',
  cleanup_pending: 'Retry the previous cleanup first.',
  cleanup_uncertain: 'Cleanup is unconfirmed. Use retry cleanup to check the original selection.',
  invalid_icon: 'Choose a smaller PNG or JPEG image.',
  invalid_request: 'Check the values and try again.',
  invalid_grant: 'An inbox is unavailable. Review the saved grants and try again.',
}

export const callbackMessage = code => messages[code] || messages.authorization_failed
export const userError = userMessage => Object.assign(new Error(), {userMessage})

export async function api(path, method = 'GET', data, signal) {
  const response = await fetch('/admin/' + path, {
    method, credentials: 'same-origin', mode: 'same-origin', cache: 'no-store', redirect: 'error',
    // Firefox sends Origin: null on POST under the page's no-referrer policy.
    referrerPolicy: 'strict-origin',
    headers: method === 'GET' ? {} : {'X-Admin': '1', 'Content-Type': 'application/json'},
    body: data === undefined ? undefined : JSON.stringify(data),
    signal,
  })
  if (response.status === 204) return
  const result = await response.json().catch(() => null)
  if (response.ok && result) return result
  const code = result?.error
  const message = messages[code] || ({
    401: 'Your session expired. Reload the page to reconnect.',
    403: 'Owner access is required. Reload through your private dashboard address.',
    404: 'This item is no longer available. Reload to see the latest changes.',
    409: 'The settings or request changed. Reload to review the current state.',
    422: messages.invalid_request,
    503: 'The service is unavailable. Try again shortly.',
  })[response.status] || 'Gateway could not complete this request. Check the settings and try again.'
  throw Object.assign(userError(message), {status: response.status, code})
}

export const get = (path, signal) => api(path, 'GET', undefined, signal)
export const post = (path, data, signal) => api(path, 'POST', data, signal)
