"""Render a copy of the bundled app in headless Chrome with an offline file service."""
from pathlib import Path
import os
import re
import shutil
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = r"""
<script>
const input = { name:'report.txt', path:'C:/Demo/report.txt', ext:'txt', size:2, category:'文档', rule_hit:true }
const langs = [], calls = []
window.__TAURI_INTERNALS__ = {invoke: async (_, {method:name, args}) => {
  calls.push(name)
  if (name === 'v2_migration_status') return {active:false,done:true}
  if (name === 'app_version') return {version:'test'}
  if (name === 'get_ui_state') return {state:{lang:'ru',last_view:'organizer',onboarded:'1'}}
  if (name === 'pick_folder') return 'C:/Demo'
  if (name === 'scan_folder') return {files:[input], ambiguous:0}
  if (name === 'list_templates') return {templates:[]}
  if (name === 'history') return {batches:[]}
  if (name === 'quarantine_status') return {items:[]}
  if (name === 'build_plan') {
    langs.push(args[4])
    const dir = args[4] === 'ru' ? 'Документы' : 'Documents'
    return {summary:{},plan:[{action:'move',src:input.path,category:input.category,dst:'C:/Demo/'+dir+'/report.txt'}]}
  }
  return {}
}}
window.addEventListener('load', async () => {
  const wait = () => new Promise(resolve => setTimeout(resolve,200))
  const button = label => Array.from(document.querySelectorAll('button'))
    .find(el => el.offsetWidth && el.textContent.trim() === label)
  function check(condition, label) { if (!condition) throw new Error(label) }
  async function click(label) {
    const el = button(label)
    check(el && !el.disabled, 'Unavailable button ' + label)
    el.click()
    await wait()
  }
  try {
    await wait()
    await click('Выбрать папку')
    await click('Посмотреть план')
    check(langs.join() === 'ru', 'Russian preview')
    check(!/\p{Script=Han}/u.test(document.body.innerText), 'Chinese label in Russian view')
    check(button('Перенести выбранные (0)')?.disabled, 'Empty selection')
    await click('EN')
    check(!button('Move selected (0)'), 'Stale plan')
    await click('Preview moves')
    check(langs.join() === 'ru,en', 'English preview')
    check(!/\p{Script=Han}/u.test(document.body.innerText), 'Chinese label in English view')
    check(button('Move selected (0)')?.disabled, 'Empty selection in English')
    check(!calls.includes('execute_plan'), 'Unexpected move')
    document.documentElement.dataset.smoke = 'passed'
  } catch (e) {
    document.documentElement.dataset.smoke = 'failed ' + e.message + ' ' + document.body.innerText.slice(0,600)
  }
})
</script>
"""


def main():
    browser = shutil.which("chrome") or shutil.which("chromium") or str(
        Path(os.environ.get('ProgramFiles', '')) / 'Google/Chrome/Application/chrome.exe')
    bundle = (ROOT / 'frontend/dist/index.html').read_text(encoding='utf-8')
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        page = Path(tmp) / 'smoke.html'
        page.write_text(bundle.replace('<head>', '<head><meta charset="utf-8">' + SCRIPT, 1), encoding='utf-8')
        proc = subprocess.run([browser, '--headless', '--disable-gpu', '--no-first-run',
                               '--disable-background-networking', '--window-size=1280,900',
                               '--user-data-dir=' + str(Path(tmp) / 'profile'), '--dump-dom',
                               '--virtual-time-budget=5000', page.as_uri()],
                              capture_output=True, timeout=60, encoding='utf-8', errors='replace')
        result = re.search(r'<html[^>]+data-smoke="([^"]+)"', proc.stdout)
        if not result or result[1] != 'passed':
            raise SystemExit(result[1] if result else proc.stderr[-1000:] or 'No smoke result')
        print('Russian and English previews, plan invalidation and explicit selection passed.')


if __name__ == '__main__':
    main()
