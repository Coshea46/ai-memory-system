import {el, icon} from './ui.js'
import {userError} from './api.js'

const brands = [
  ['openai', /\b(open ?ai|chat ?gpt|codex|gpt)[0-9]*\b/],
  ['claude-color', /\bclaude\b/],
  ['anthropic', /\banthropic\b/],
  ['gemini-color', /\bgemini\b/],
  ['githubcopilot', /\bgithub copilot\b/],
  ['copilot-color', /\bcopilot\b/],
  ['ollama', /\bollama\b/],
  ['meta-color', /\b(llama[0-9]*|meta ai)\b/],
  ['deepseek-color', /\bdeep ?seek\b/],
  ['grok', /\bgrok\b/],
  ['perplexity-color', /\bperplexity\b/],
  ['mistral-color', /\bmistral\b/],
  ['qwen-color', /\bqwen[0-9]*\b/],
]

export function brand(name) {
  const label = name.trim().toLowerCase().replace(/[-_]+/g, ' ')
  return brands.find(([, pattern]) => pattern.test(label))?.[0]
}

export function avatar({name, icon: custom}) {
  const logo = brand(name)
  const mark = custom?.startsWith('data:image/png;base64,') ? el('img', {alt: '', src: custom, class: 'custom'})
    : logo ? el('img', {alt: '', src: '/icons/' + logo + '.svg', class: logo.endsWith('-color') ? '' : 'mono'})
      : icon('model')
  return el('span', {class: 'avatar', 'aria-hidden': 'true'}, mark)
}

// Read dimensions before the browser allocates a full decoded raster.
function dimensions(bytes, type) {
  const data = new DataView(bytes)
  if (type === 'image/png' && data.getUint32(0) === 0x89504e47 && data.getUint32(4) === 0x0d0a1a0a &&
    data.getUint32(8) === 13 && data.getUint32(12) === 0x49484452) {
    return [data.getUint32(16), data.getUint32(20)]
  }
  if (type === 'image/jpeg' && data.getUint16(0) === 0xffd8) {
    let offset = 2
    while (offset + 9 <= data.byteLength && data.getUint8(offset) === 0xff) {
      const marker = data.getUint8(offset + 1)
      const length = data.getUint16(offset + 2)
      if (length < 2 || marker === 0xda) break
      if ([0xc0, 0xc1, 0xc2].includes(marker)) return [data.getUint16(offset + 7), data.getUint16(offset + 5)]
      offset += 2 + length
    }
  }
  return []
}

export async function customIcon(file) {
  const invalid = userError('Choose a PNG or JPEG up to 1 MB and 2048 × 2048 pixels.')
  if (!file || file.size > 1000000 || file.size < 24) throw invalid
  const size = dimensions(await file.arrayBuffer(), file.type)
  if (size.length !== 2 || size.some(value => value < 1 || value > 2048)) throw invalid
  const image = await createImageBitmap(file).catch(() => { throw invalid })
  try {
    const canvas = document.createElement('canvas')
    canvas.width = canvas.height = 96
    const side = Math.min(image.width, image.height)
    canvas.getContext('2d').drawImage(image, (image.width - side) / 2, (image.height - side) / 2,
      side, side, 0, 0, 96, 96)
    return canvas.toDataURL('image/png')
  } finally { image.close() }
}
