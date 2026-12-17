import { ElMessage } from 'element-plus'
export const warn = (e: unknown) =>
  ElMessage.error(e instanceof Error ? e.message : '请检查服务连接')
export const admin = location.pathname.startsWith('/admin')
const storage = admin ? sessionStorage : localStorage
const key = admin ? 'operator' : 'visitor'
export const token = () => storage.getItem(key) || ''
export const save = (v: string) => storage.setItem(key, v)
export async function api<T = unknown>(
  path: string,
  body?: unknown,
  method = body === undefined ? 'GET' : 'POST',
): Promise<T> {
  const headers: Record<string, string> = { 'Content-Type': 'application/json' }
  if (token())
    headers[admin ? 'Authorization' : 'X-Visitor-Token'] = admin ? 'Bearer ' + token() : token()
  const response = await fetch('/api/v1/' + path, {
    method,
    headers,
    body: JSON.stringify(body),
    signal: AbortSignal.timeout(24000),
  })
  if (response.status === 401 && token()) {
    save('')
    location.replace(
      admin
        ? '/admin/login?next=' + encodeURIComponent(location.pathname + location.search)
        : '/chat',
    )
  }
  const text = await response.text()
  let result: { detail?: string } | null = null
  try {
    result = text ? JSON.parse(text) : null
  } catch {
    result = null
  }
  if (!response.ok) {
    throw new ApiError(
      result?.detail || (response.status === 401 ? '登录已失效，请重新登录' : '服务暂时不可用'),
      response.status,
    )
  }
  if (result === null) throw new ApiError('服务返回格式异常', response.status)
  return result as T
}

export class ApiError extends Error {
  constructor(
    message: string,
    public status: number,
  ) {
    super(message)
  }
}
