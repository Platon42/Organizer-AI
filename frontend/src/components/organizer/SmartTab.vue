<script setup>
import { computed, h, onUnmounted, reactive, ref, watch } from 'vue'
import { NAlert, NButton, NCheckbox, NDataTable, NInput, NInputNumber, NProgress, NSelect, NTag, NText, useMessage } from 'naive-ui'
import { useI18n } from 'vue-i18n'
import { api } from '../../lib/bridge'

const { t, locale } = useI18n()
const emit = defineEmits(['executed'])
const msg = useMessage()
const tr = (key, vars) => t('smart.' + key, vars || {})
const storage = 'organizer.profiles.v1'
const defaults = { base: 'http://127.0.0.1:1234/v1', model: '', planner: '', batch: 6,
  chars: 600, timeout: 120, temperature: 0.1, maxTokens: 1800, parallel: 1 }
const config = reactive({ ...defaults })
const profiles = ref([])
try {
  const saved = JSON.parse(localStorage.getItem(storage) || '[]')
  if (Array.isArray(saved)) profiles.value = saved
} catch { /* optional */ }
const key = ref('')
const remote = ref(false)
const models = ref([])
const guidance = ref('')
const source = ref('')
const target = ref('')
const paths = ref([])
const outline = ref('')
const folders = computed(() => outline.value.split('\n').map(s => s.trim()).filter(Boolean))
const options = computed(() => folders.value.map(value => ({ value, label: value })))
const phase = ref('')
const busy = computed(() => Boolean(phase.value))
const paused = ref(false)
const rows = ref([])
const checked = ref([])
const plan = ref(null)
const error = ref('')
const current = ref('')
const active = ref('')
const usage = reactive({ tokens: 0, output: 0, seconds: 0, elapsed: 0 })
const selected = computed(() => rows.value.filter(r => r.folder && r.stamp))
const complete = computed(() => paths.value.length > 0 && rows.value.length === paths.value.length)
const eta = computed(() => rows.value.length
  ? Math.ceil(usage.elapsed * (paths.value.length - rows.value.length) / rows.value.length) : 0)
const local = computed(() => {
  try { return ['127.0.0.1', 'localhost', '[::1]'].includes(new URL(config.base).hostname) }
  catch { return false }
})
const rpc = (op, opts) => api('smart_organize', op, JSON.parse(JSON.stringify(opts)))
const request = (op, extra = {}) => rpc(op, { ...config, key: key.value, remote: remote.value,
  lang: locale.value, root: source.value, guidance: guidance.value, ...extra })
function clearPlan() { plan.value = null; checked.value = [] }
let revision = 0
function reset() {
  revision++
  clearPlan()
  rows.value = []
  paused.value = false
  error.value = ''
  current.value = ''
  active.value = ''
  Object.assign(usage, { tokens: 0, output: 0, seconds: 0, elapsed: 0 })
}
watch([outline, guidance, () => config.model, () => config.planner, () => config.chars,
  () => config.temperature, locale], reset, { flush: 'sync' })
watch(target, clearPlan)
watch(() => config.base, () => {
  remote.value = false
  key.value = ''
  models.value = []
  reset()
}, { flush: 'sync' })
onUnmounted(() => { paused.value = true })

function save() {
  try {
    const url = new URL(config.base)
    if (url.username || url.password || url.search || url.hash ||
        (!local.value && url.protocol !== 'https:')) throw new Error()
  } catch { return msg.warning('URL · http://127.0.0.1:1234/v1') }
  const name = config.model + ' · ' + config.base
  const next = [{ name, ...config }, ...profiles.value.filter(p => p.name !== name)].slice(0, 12)
  try {
    localStorage.setItem(storage, JSON.stringify(next))
    profiles.value = next
    msg.success(tr('saved'))
  } catch (e) { msg.error(String(e)) }
}
function load(name) {
  const p = profiles.value.find(item => item.name === name)
  if (p) for (const k of Object.keys(defaults)) config[k] = p[k] ?? defaults[k]
}
async function run(action, fn) {
  if (busy.value) return
  phase.value = action
  error.value = ''
  try { await fn() } catch (e) { error.value = String(e) }
  finally { phase.value = '' }
}
async function scan() {
  const path = await api('pick_folder')
  if (!path) return
  reset()
  paths.value = []
  outline.value = ''
  target.value = source.value = path
  const result = await api('scan_folder', path)
  paths.value = result.files.map(f => f.path).sort()
  if (!paths.value.length) msg.info(t('org.msgNoFiles'))
}
async function chooseTarget() {
  const folder = await api('pick_folder')
  if (folder) target.value = folder
}
async function list() {
  const result = await request('models')
  models.value = result.models.map(value => ({ value, label: value }))
  if (!models.value.length) msg.warning(tr('manual'))
}
async function test() {
  for (const model of new Set([config.model, config.planner || config.model])) {
    await request('test', { model })
    msg.success(model + ' · ' + tr('tested'))
  }
}
async function suggest() {
  const n = Math.min(24, paths.value.length)
  const sample = Array.from({ length: n }, (_, i) =>
    paths.value[Math.round(i * (paths.value.length - 1) / Math.max(1, n - 1))])
  const requestRevision = revision
  const result = await request('suggest', { paths: sample, model: config.planner || config.model })
  if (revision !== requestRevision) return
  outline.value = result.folders.join('\n')
}
async function classify() {
  clearPlan()
  if (complete.value) reset()
  paused.value = false
  const requestRevision = revision
  active.value = config.model
  const size = config.batch || defaults.batch
  const parallel = config.parallel || 1
  const started = Date.now()
  const prior = usage.elapsed
  const timer = setInterval(() => { if (requestRevision === revision) usage.elapsed = prior + (Date.now() - started) / 1000 }, 500)
  try {
    while (!paused.value && !complete.value) {
      const first = rows.value.length
      const group = paths.value.slice(first, first + size * parallel)
      current.value = group[0].split(/[\\/]/).pop()
      const batches = []
      for (let i = 0; i < group.length; i += size) {
        batches.push(request('classify', { paths: group.slice(i, i + size), folders: folders.value }))
      }
      const results = await Promise.allSettled(batches)
      if (requestRevision !== revision) return
      for (const item of results) {
        if (item.status === 'rejected') throw item.reason
        const batch = item.value
        rows.value.push(...batch.rows)
        for (const k of ['tokens', 'output', 'seconds']) usage[k] += Number(batch.usage[k]) || 0
      }
    }
  } finally {
    clearInterval(timer)
    current.value = ''
    if (requestRevision === revision) usage.elapsed = prior + (Date.now() - started) / 1000
  }
}
function params() { return { root: source.value, target: target.value } }
async function preview() {
  clearPlan()
  const requestRevision = revision
  const result = await rpc('preview', { ...params(), rows: selected.value })
  if (requestRevision === revision) plan.value = result
}
async function execute() {
  const keep = new Set(checked.value)
  const moves = plan.value.plan.filter(r => r.action === 'move' && keep.has(r.src))
  if (!moves.length) return
  const requestRevision = revision
  const check = await rpc('verify', { ...params(), rows: moves })
  if (!check.ok || requestRevision !== revision) throw new Error(tr('stale'))
  const result = await api('execute_plan', JSON.parse(JSON.stringify(moves)))
  const ok = result.results.filter(r => r.ok).length
  const fail = moves.length - ok
  if (fail) msg.warning(t('org.msgDonePartial', { ok, fail }))
  else msg.success(t('org.msgDoneMove', { ok }))
  reset()
  paths.value = []
  emit('executed')
}
const mono = text => h('span', { class: 'mono', title: text }, text)
const columns = computed(() => [
  { title: t('org.colSrc'), key: 'path', ellipsis: true, render: r => mono(r.path.slice(source.value.length + 1)) },
  { title: tr('folder'), key: 'folder', width: 235, render: r => r.stamp
    ? h(NSelect, { size: 'small', options: options.value, value: r.folder || null, clearable: true,
      disabled: busy.value, placeholder: tr('review'),
      onUpdateValue: v => { r.folder = v || ''; clearPlan() } })
    : h(NTag, { size: 'small' }, { default: () => tr('skip') }) },
  { title: t('org.colReason'), key: 'reason', ellipsis: { tooltip: true } },
])
const planColumns = computed(() => [
  { type: 'selection', disabled: r => r.action !== 'move' },
  { title: t('org.colSrc'), key: 'src', ellipsis: { tooltip: true } },
  { title: t('org.colDst'), key: 'dst', ellipsis: { tooltip: true } },
  { title: tr('action'), key: 'action', width: 125, render: r => tr(r.action) },
])
</script>

<template>
  <div class="smart">
    <div class="line">
      <n-button type="primary" :disabled="busy" :loading="phase === 'scan'" @click="run('scan', scan)">{{ tr('choose') }}</n-button>
      <n-text class="path" :title="source">{{ source || t('org.pickPh') }}</n-text>
      <n-tag v-if="paths.length" :bordered="false">{{ t('org.filesN', { n: paths.length }) }}</n-tag>
    </div>
    <details class="panel" open>
      <summary><strong>{{ tr('connection') }}</strong> · {{ config.model || tr('manual') }}</summary>
      <div class="line">
        <n-tag :type="local ? 'success' : 'warning'" size="small">{{ local ? tr('local') : 'HTTPS' }}</n-tag>
        <n-select v-if="profiles.length" class="grow" :disabled="busy" :value="null" :placeholder="tr('profiles')"
          :options="profiles.map(p => ({label: p.name, value: p.name}))" @update:value="load" />
        <n-button size="small" :disabled="busy || !config.model || !config.base" @click="save">{{ tr('save') }}</n-button>
      </div>
      <div class="line">
        <n-input class="grow" v-model:value="config.base" :disabled="busy" placeholder="URL · http://127.0.0.1:1234/v1" />
        <n-input class="secret" v-model:value="key" type="password" :disabled="busy" :placeholder="tr('key')" />
        <n-button :disabled="busy" :loading="phase === 'models'" @click="run('models', list)">{{ tr('fetch') }}</n-button>
      </div>
      <n-checkbox v-if="!local" v-model:checked="remote" :disabled="busy">{{ tr('remote') }} {{ config.base }}</n-checkbox>
      <div class="grid">
        <label>{{ tr('sorter') }}
          <n-select v-model:value="config.model" :disabled="busy" :options="models" filterable tag :placeholder="tr('manual')" />
        </label>
        <label>{{ tr('planner') }}
          <n-select v-model:value="config.planner" :disabled="busy" :options="models" filterable tag clearable :placeholder="tr('same')" />
        </label>
      </div>
      <div class="line">
        <n-button :disabled="busy || !config.model" :loading="phase === 'test'" @click="run('test', test)">{{ tr('test') }}</n-button>
        <n-text depth="3">{{ tr('privacy') }}</n-text>
      </div>
      <details>
        <summary>{{ tr('params') }}</summary>
        <div class="grid settings">
          <label v-for="item in [['batch',1,12,1],['chars',0,1400,100],['parallel',1,3,1],['timeout',5,600,5],['temperature',0,1,0.1],['maxTokens',128,4096,128]]" :key="item[0]">
            {{ tr(item[0]) }}
            <n-input-number v-model:value="config[item[0]]" :disabled="busy" :min="item[1]" :max="item[2]" :step="item[3]" :precision="item[0] === 'temperature' ? 1 : 0" :clearable="false" />
          </label>
        </div>
      </details>
    </details>
    <div v-if="paths.length" class="panel">
      <div class="line">
        <strong>{{ tr('structure') }}</strong>
        <n-button :loading="phase === 'suggest'" :disabled="busy || !config.model" @click="run('suggest', suggest)">{{ tr('suggest') }}</n-button>
      </div>
      <n-input v-model:value="guidance" :disabled="busy" :maxlength="600" :placeholder="tr('guide')" />
      <n-input v-model:value="outline" type="textarea" :disabled="busy" :autosize="{ minRows: 3, maxRows: 8 }" :placeholder="tr('outline')" />
      <n-text depth="3">{{ tr('hint') }}</n-text>
      <div class="line">
        <n-button type="primary" :disabled="busy || !config.model || !folders.length" :loading="phase === 'classify'" @click="run('classify', classify)">
          {{ rows.length && !complete ? tr('resume') : tr('analyze') }}
        </n-button>
        <n-button v-if="phase === 'classify'" :disabled="paused" @click="paused = true">{{ paused ? tr('pausing') : tr('pause') }}</n-button>
        <n-text v-if="active">{{ active }} · {{ rows.length }} / {{ paths.length }} · {{ current }}</n-text>
      </div>
      <template v-if="active">
        <n-progress :percentage="Math.floor(100 * rows.length / paths.length)" :processing="phase === 'classify'" />
        <n-text depth="3">{{ tr('elapsed') }} {{ Math.round(usage.elapsed) }} {{ tr('seconds') }}
          <template v-if="eta"> · ≈ {{ eta }} {{ tr('seconds') }} {{ tr('left') }}</template>
          <template v-if="usage.tokens"> · {{ usage.tokens }} {{ tr('tokens') }}</template>
          <template v-if="usage.seconds && usage.output"> · {{ (usage.output / usage.seconds).toFixed(1) }} {{ tr('speed') }}</template>
        </n-text>
      </template>
    </div>
    <n-alert v-if="error" type="error">{{ error }}</n-alert>
    <template v-if="rows.length && !busy && !plan">
      <n-text>{{ tr('ready', { n: selected.length, skipped: rows.length - selected.length }) }}</n-text>
      <n-data-table :columns="columns" :data="rows" :row-key="r => r.path" virtual-scroll :max-height="280" size="small" />
      <div class="line">
        <n-button :disabled="busy" @click="run('target', chooseTarget)">{{ tr('target') }}</n-button>
        <n-text class="path" :title="target">{{ target }}</n-text>
        <n-button type="primary" :disabled="busy || !selected.length" @click="run('preview', preview)">{{ t('org.buildPlan') }}</n-button>
      </div>
    </template>
    <template v-if="plan">
      <div class="line">
        <n-button :disabled="busy" @click="clearPlan">← {{ t('org.editPlan') }}</n-button>
        <n-text>{{ t('org.reviewHint') }}</n-text>
      </div>
      <n-data-table v-model:checked-row-keys="checked" :columns="planColumns" :data="plan.plan" :row-key="r => r.src" virtual-scroll :max-height="320" size="small" />
      <div class="line">
        <n-button type="primary" :disabled="busy || !checked.length" :loading="phase === 'execute'" @click="run('execute', execute)">{{ t('org.confirmRun', {n:checked.length}) }}</n-button>
        <n-text depth="3">{{ t('org.undoHint') }}</n-text>
      </div>
    </template>
  </div>
</template>

<style scoped>
.smart,.panel { display: grid; gap: 14px; min-width: 0; grid-template-columns: minmax(0,1fr); }
.panel { padding: 16px; border: 1px solid rgba(128,128,128,.22); border-radius: 12px; }
.line { display:flex; flex-wrap:wrap; align-items:center; gap:10px; }
.grid { display:grid; gap:12px; grid-template-columns:repeat(auto-fit,minmax(210px,1fr)); }
.settings { margin-top:12px; grid-template-columns:repeat(auto-fit,minmax(145px,1fr)); }
label { display:grid; gap:5px; font-size:12px; min-width:0; }
.grow,.path { flex:1 1 220px; min-width:0; }
.secret { flex: 0 1 180px; }
.path { white-space:nowrap; text-overflow:ellipsis; overflow:hidden; }
details.panel[open] > * + * { margin-top: 12px; }
summary { cursor:pointer; font-size:13px; }
</style>
