import test from 'node:test'
import assert from 'node:assert/strict'
import {readFileSync} from 'node:fs'
import {brand, customIcon} from '../src/branding.js'

test('provider aliases resolve to bundled display assets, including names inside labels', () => {
  for (const [name, expected] of [
    ['Claude', 'claude-color'], ['My ChatGPT', 'openai'], ['OpenAI', 'openai'],
    ['Gemini', 'gemini-color'], ['GitHub Copilot', 'githubcopilot'], ['Copilot', 'copilot-color'],
    ['Anthropic', 'anthropic'], ['Study-Ollama', 'ollama'], ['Qwen3', 'qwen-color'],
    ['Mistral', 'mistral-color'], ['Perplexity', 'perplexity-color'], ['Llama', 'meta-color'],
    ['DeepSeek', 'deepseek-color'], ['Grok', 'grok'],
  ]) {
    assert.equal(brand(name), expected)
    const logo = readFileSync(new URL('../src/icons/' + expected + '.svg', import.meta.url), 'utf8')
    assert.doesNotMatch(logo, /<script|<image|href=|onload=/i)
  }
  for (const name of ['Study assistant', 'https://example.org/icon.png', '', '<img src=x>']) {
    assert.equal(brand(name), undefined)
  }
})

test('oversized, vector and malformed raster inputs fail before decoding', async () => {
  const tooWide = Uint8Array.from([137, 80, 78, 71, 13, 10, 26, 10, 0, 0, 0, 13,
    73, 72, 68, 82, 0, 0, 8, 1, 0, 0, 0, 1])
  for (const file of [
    new Blob([tooWide], {type: 'image/png'}),
    new Blob([new Uint8Array(1_000_001)], {type: 'image/jpeg'}),
    new Blob(['<svg xmlns="http://www.w3.org/2000/svg"></svg>'], {type: 'image/svg+xml'}),
    new Blob(['<svg xmlns="http://www.w3.org/2000/svg"></svg>'], {type: 'image/jpeg'}),
  ]) {
    await assert.rejects(customIcon(file), error => error.userMessage.includes('PNG or JPEG'))
  }
})
