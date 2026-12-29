import assert from 'node:assert/strict'
import en from '../frontend/src/locales/en.js'
import ru from '../frontend/src/locales/ru.js'
import { smartEn, smartRu } from '../frontend/src/locales/smart.js'
import { localizeResult, serviceText } from '../frontend/src/lib/serviceText.js'

let count = 0
function compare(a, b, path = '') {
  if (typeof a === 'string') {
    assert.equal(typeof b, 'string', path)
    assert.doesNotMatch(a + b, /\p{Script=Han}/u, path)
    const variables = s => (s.match(/\{[\w]+\}/g) || []).sort()
    assert.deepEqual(variables(a), variables(b), path)
    count++
    return
  }
  assert.deepEqual(Object.keys(a).sort(), Object.keys(b).sort(), path)
  for (const key of Object.keys(a)) compare(a[key], b[key], path + '.' + key)
}
compare({ ...en, smart: smartEn }, { ...ru, smart: smartRu })
globalThis.document = { documentElement: { lang: 'ru' } }
assert.match(serviceText('Model ID required'), /Укажите/)
const result = localizeResult({ error: '目标目录无效', name: '报告.pdf' })
assert.equal(result.name, '报告.pdf')
assert.match(result.error, /папке/)
assert.equal(localizeResult({ error: '覆盖' }, 'switch_data_dir').requiresOverwrite, true)
console.log(count, 'matching Russian and English messages')
