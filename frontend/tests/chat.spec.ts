import { test, expect } from '@playwright/test'

test('Swagger 无需外网即可渲染接口列表', async ({ page }) => {
  const api = 'http://127.0.0.1:18081'
  await page.route('**/*', (route) =>
    route
      .request()
      .url()
      .startsWith(api + '/')
      ? route.continue()
      : route.abort(),
  )
  await page.goto(api + '/docs')
  await expect(page.locator('.opblock').first()).toBeVisible()
  await expect(
    page.locator('.opblock-summary-path').filter({ hasText: '/api/v1/admin/login' }),
  ).toBeVisible()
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

test('管理端配置版本、规则编辑与 FAQ 失效', async ({ page, browser, baseURL }) => {
  await page.goto('/admin/agent')
  await page.locator('input[type=password]').fill('test-only')
  await page.getByRole('button', { name: '登录工作台' }).click()
  await expect(page.locator('.agent-grid')).toBeVisible()
  await page.locator('.pair input').first().fill('小青')
  await page.getByRole('button', { name: '保存为新版本' }).click()
  await expect(page.getByText('当前 v2')).toBeVisible()
  const visitor = await browser.newPage({ baseURL })
  await visitor.goto('/chat')
  await expect(visitor.getByText('您好，我是小青')).toBeVisible()
  await page.getByRole('link', { name: '业务资料' }).click()
  await page.getByRole('button', { name: /业务规则/ }).click()
  await page.locator('tr').filter({ hasText: 'P04' }).getByText('编辑').click()
  await page.locator('.editor textarea').fill('样品申请一次 100 美元')
  await page.getByRole('button', { name: '保存资料' }).click()
  await expect(page.locator('tr').filter({ hasText: 'P04' })).toContainText('100 美元')
  await page.getByRole('button', { name: /常见问答/ }).click()
  await expect(page.locator('tr').filter({ hasText: 'Q09' })).toContainText('引用失效')
  await visitor.locator('textarea').fill('两款样品一次申请要付两次服务费吗？')
  await visitor.locator('textarea').press('Enter')
  await expect(visitor.locator('article').last()).toContainText('100 美元')
  await page.locator('tr').filter({ hasText: 'Q09' }).getByText('编辑').click()
  await page.locator('.editor textarea').fill('多款一起申请只收一次 100 美元')
  await page.getByRole('checkbox').check()
  await page.getByRole('button', { name: '保存资料' }).click()
  await expect(page.locator('tr').filter({ hasText: 'Q09' }).locator('.el-tag')).toHaveText('启用')
  await visitor.close()
})

test('商品新增、搜索、停用、启用和删除', async ({ page }) => {
  await page.goto('/admin/knowledge')
  await page.locator('input[type=password]').fill('test-only')
  await page.getByRole('button', { name: '登录工作台' }).click()
  await page.getByRole('button', { name: '新增商品' }).click()
  await page.getByPlaceholder('保存后不可修改').fill('TEST01')
  for (const [key, value] of Object.entries({
    商品名称: '装饰摆件',
    分类: '摆件',
    规格: '10 cm',
    材质: '陶瓷',
    定制工艺: '印刷',
    装箱量: '20 个/箱',
  })) {
    await page.getByLabel(key, { exact: true }).fill(value)
  }
  const colors = page.getByPlaceholder('输入颜色后按回车')
  await colors.fill('浅绿')
  await colors.press('Enter')
  await page.getByRole('button', { name: '保存资料' }).click()
  await expect(page.locator('.editor')).not.toBeVisible()
  await page.getByPlaceholder('搜索编号、标题或内容').fill('TEST01')
  const row = page.locator('tbody tr').filter({ hasText: 'TEST01' })
  await expect(row).toContainText('装饰摆件')
  for (const op of ['停用', '启用', '删除']) {
    await row.getByRole('button', { name: op }).click()
    await page.locator('.el-message-box').getByRole('button', { name: op }).click()
    if (op !== '删除')
      await expect(row.locator('.el-tag')).toHaveText(op === '停用' ? '已停用' : '启用')
  }
  await expect(page.getByText('没有匹配的资料')).toBeVisible()
})

test('比较商品后选择后者并保留采购信息', async ({ browser, page, baseURL }) => {
  await page.goto('/chat')
  const box = page.locator('textarea')
  await box.fill('C102 和 C101 对比')
  await box.press('Enter')
  await expect(page.locator('article').last()).toContainText('C101 · v1')
  await box.fill('后者需要印 Logo，白色，采购 350 个')
  await box.press('Enter')
  await expect(box).toBeEnabled()
  const agent = await browser.newPage({ baseURL })
  await agent.goto('/admin/login')
  await agent.locator('input[type=password]').fill('test-only')
  await agent.getByRole('button', { name: '登录工作台' }).click()
  for (const text of ['C101', '350 个', '白色', 'LOGO'])
    await expect(agent.locator('aside')).toContainText(text)
  await agent.close()
})

test('单会话模拟、查看重试结果和客户恢复', async ({ browser, page, baseURL }) => {
  const agent = await browser.newPage({ baseURL })
  await page.goto('/chat')
  const input = page.getByRole('textbox', { name: '消息' })
  await expect(input).toBeEnabled()
  await agent.goto('/admin/login')
  await agent.locator('input[type=password]').fill('test-only')
  await agent.getByRole('button', { name: '登录工作台' }).click()
  await agent.getByText('本会话调用记录').click()
  await agent.getByText('应用到下一条').click()
  await expect(agent.getByText(/待触发/)).toBeVisible()
  await input.fill('B203 有什么颜色')
  await input.press('Enter')
  await expect(page.locator('article').last()).toContainText('深蓝色')
  await agent.getByText('刷新记录').click()
  await expect(agent.locator('tbody tr')).toHaveCount(2)
  await expect(agent.locator('tbody tr').first()).toContainText('已发送')
  await expect(agent.locator('tbody tr').last()).toContainText('准备重试')
  await agent.getByText('仅异常').click()
  await expect(agent.locator('tbody tr')).toHaveCount(1)
  await agent.locator('tbody button').first().click()
  await expect(agent.locator('tbody tr')).toHaveCount(2)
  await agent.close()
})
