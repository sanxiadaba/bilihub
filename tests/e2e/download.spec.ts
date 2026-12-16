import { expect, test } from '@playwright/test'

// 下载离线冒烟：UI 与接口校验；真实 yt-dlp 下载由集成测试（env 门控）覆盖。
test('下载页拒绝非 B 站链接，任务列表可用', async ({ page }) => {
  await page.goto('/download')
  await expect(page.getByRole('heading', { name: '视频下载' })).toBeVisible()

  const rejected = await page.evaluate(async () => {
    const response = await fetch('/api/download', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json', 'X-Bilibili-Tool-Request': '1' },
      body: JSON.stringify({ url: 'https://evil.example/video', all_parts: true })
    })
    return { status: response.status, body: await response.json() }
  })
  expect(rejected.status).toBe(400)
  expect(rejected.body.detail).toContain('只支持')

  const tasks = await page.evaluate(async () => {
    const response = await fetch('/api/download')
    return { status: response.status, body: await response.json() }
  })
  expect(tasks.status).toBe(200)
  expect(Array.isArray(tasks.body.recent)).toBe(true)
})

test('多 P 未显式指定会报错', async ({ page }) => {
  await page.goto('/download')
  const result = await page.evaluate(async () => {
    const response = await fetch('/api/download', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json', 'X-Bilibili-Tool-Request': '1' },
      body: JSON.stringify({ url: 'BV1xx411c7mD' })
    })
    return { status: response.status, body: await response.json() }
  })
  expect(result.status).toBe(400)
  expect(result.body.detail).toContain('parts')
})
