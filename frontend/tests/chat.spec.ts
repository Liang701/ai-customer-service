import { test, expect } from '@playwright/test'

test('Swagger 无需外网即可渲染接口列表', async ({ page }) => {
  const api = 'http://127.0.0.1:18081'
  await page.route('**/*', route =>
    route.request().url().startsWith(api + '/') ? route.continue() : route.abort()
  )
  await page.goto(api + '/docs')
  await expect(page.locator('.opblock').first()).toBeVisible()
  await expect(page.locator('.opblock-summary-path').filter({hasText:'/api/v1/admin/login'})).toBeVisible()
})
import { createServer, type ViteDevServer } from 'vite'

let server: ViteDevServer
test.beforeAll(async () => {
  if (process.env.TEST_API_TARGET !== 'http://127.0.0.1:18081')
    throw Error('Run python -m backend.browser_test')
  server = await createServer({ server: { host: '127.0.0.1', port: 15174, strictPort: true } })
  await server.listen()
})
test.afterAll(async () => {
  await server?.close()
})

test('客户咨询、人工接管、恢复及会话隔离', async ({ browser, page, baseURL }) => {
  const agent = await browser.newPage({ baseURL })
  await page.goto('/chat')
  const input = page.getByRole('textbox', { name: '消息' })
  await expect(input).toBeEnabled()
  await page.getByText('200 个带拉链的帆布袋有哪些颜色？').click()
  await expect(page.locator('article').last()).toContainText('米色、深蓝色')
  await input.fill('改成 350 个，周五能到吗？')
  await input.press('Enter')
  await expect(page.locator('article').last()).toContainText('B203 350 个')
  await page.getByRole('button', { name: '转人工' }).click()
  await expect(page.locator('.event').last()).toContainText('已申请人工')
  await agent.goto('/admin/login')
  await agent.locator('input[type=password]').fill('test-only')
  await agent.getByRole('button', { name: '登录工作台' }).click()
  await expect(agent.locator('aside')).toContainText('350')
  await agent.getByRole('button', { name: '接管' }).click()
  await expect(page.locator('.event').last()).toContainText('人工客服已接入')
  await input.fill('还要定制 Logo')
  await input.press('Enter')
  await expect(agent.locator('article').last()).toContainText('还要定制 Logo')
  await agent.locator('textarea').fill('请提供图稿')
  await agent.locator('textarea').press('Enter')
  await expect(page.locator('article').last()).toContainText('请提供图稿')
  await agent.getByRole('button', { name: '恢复 AI' }).click()
  await expect(page.locator('.event').last()).toContainText('已恢复 AI')
  await input.fill('样品收费？')
  await input.press('Enter')
  await expect(page.locator('article').last()).toContainText('80 美元')
  await page.getByRole('button', { name: '新建会话' }).click()
  await expect(page.locator('.welcome')).toBeVisible()
  await page.locator('.list button').filter({ hasText: '帆布袋' }).click()
  await expect(page.locator('article').last()).toContainText('80 美元')
  await agent.close()
})
