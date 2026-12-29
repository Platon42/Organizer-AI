// Only use for service diagnostics. Never translate user data, paths or model IDs.
const smartErrors = {
  'Backend timeout': 'Приложение не дождалось запуска фоновой службы.',
  'Tauri unavailable': 'Служба Tauri недоступна.',
  'API connection failed or timed out': 'Сервер не ответил. Проверьте адрес и время ожидания.',
  'API response too large': 'Слишком большой ответ API.',
  'Expected JSON from model. Check model and output limit.': 'Ожидался JSON. Проверьте модель и лимит ответа.',
  'Expected an items array': 'В ответе модели нет массива items.',
  'Invalid API URL': 'Проверьте адрес API.',
  'Invalid batch size': 'Недопустимый размер пакета.',
  'Model ID required': 'Укажите ID модели.',
  'Model did not return the test JSON': 'Модель не вернула тестовый JSON.',
  'Remote endpoint requires HTTPS and explicit permission': 'Для внешнего API нужны HTTPS и согласие на передачу данных.',
  'Expected 1–32 folders': 'Укажите от 1 до 32 папок.',
  'Duplicate or invalid folder': 'Папка указана дважды или её имя недопустимо.',
  'Invalid Windows folder name': 'Недопустимое имя папки для Windows.',
  'No local files in sample': 'В выборке нет локальных файлов.',
  'Use one to three folder levels': 'Допустимо от одного до трёх уровней папок.',
  'Use Russian or English folder names': 'Модель предложила недопустимые названия. Используйте русский или английский.',
  'Plan changed. Build a new preview.': 'План изменился. Откройте предпросмотр заново.',
  'Source changed. Scan again.': 'Файлы изменились. Сканируйте снова.',
  'Outside selected directory': 'Файл вне выбранной папки.',
  'Path leaves selected directory': 'Путь выходит за пределы выбранной папки.',
  'Unavailable file': 'Файл недоступен.',
}
const diagnostics = [
  [/文件不存在|未选择文件/, 'Select an existing file.', 'Выберите существующий файл.'],
  [/目录|路径|文件夹/, 'Check the folder path and access rights.', 'Проверьте путь к папке и права доступа.'],
  [/服务地址|地址未配置/, 'Check the API URL and model.', 'Проверьте адрес API и модель.'],
  [/密钥/, 'Check your API key.', 'Проверьте ключ API.'],
  [/向量/, 'Check the embedding model.', 'Проверьте модель векторизации.'],
  [/Ollama/, 'Check the Ollama service.', 'Проверьте, запущена ли Ollama.'],
  [/无效结构|JSON|未返回/, 'Invalid model response.', 'Модель вернула некорректный ответ.'],
  [/模型/, 'Check model availability in Settings.', 'Проверьте доступность модели в настройках.'],
  [/文本|文字/, 'Cannot extract text. Try OCR.', 'Не удалось извлечь текст. Попробуйте OCR.'],
  [/同名标签/, 'Tag already exists.', 'Такая метка уже есть.'],
  [/标签/, 'Enter a tag name.', 'Введите название метки.'],
  [/索引正在进行/, 'Stop indexing first.', 'Сначала остановите индексацию.'],
  [/索引/, 'Check indexing status.', 'Проверьте состояние индексации.'],
  [/安装包|免安装/, 'Download the portable build from GitHub Actions.', 'Скачайте портативную сборку из GitHub Actions.'],
  [/正在下载|进行中/, 'Operation in progress.', 'Операция уже выполняется.'],
  [/超时/, 'Request timed out.', 'Время ожидания истекло.'],
  [/权限|拒绝/, 'Access denied.', 'Доступ запрещён.'],
  [/移动失败/, 'Move failed. See History.', 'Ошибка переноса. Проверьте историю.'],
]
export function serviceText(value) {
  if (typeof value !== 'string') return value
  const ru = globalThis.document?.documentElement?.lang === 'ru'
  if (ru && Object.hasOwn(smartErrors, value)) return smartErrors[value]
  if (!/\p{Script=Han}/u.test(value)) return value
  const entry = diagnostics.find(([match]) => match.test(value))
  if (entry) return entry[ru ? 2 : 1]
  const code = value.match(/(?:HTTP |WinError |Errno )\d+/i)?.[0]
  return [ru ? 'Ошибка службы' : 'Service error', code].filter(Boolean).join(' · ')
}

export function localizeResult(result, method) {
  if (!result || typeof result !== 'object' || Array.isArray(result)) return result
  if (method === 'switch_data_dir' && result.error?.includes?.('覆盖')) result.requiresOverwrite = true
  if (typeof result.error === 'string') result.error = serviceText(result.error)
  if (result.ok === false && typeof result.reason === 'string') result.reason = serviceText(result.reason)
  if (typeof result.message === 'string' && /\p{Script=Han}/u.test(result.message)) {
    const ru = globalThis.document?.documentElement?.lang === 'ru'
    result.message = result.error || (ru ? 'Выполняется…' : 'Working…')
  }
  return result
}
