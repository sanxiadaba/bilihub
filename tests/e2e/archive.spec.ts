import { expect, test } from '@playwright/test'

// 归档离线冒烟：导航 + 库页面 + 只读接口。完整抓取流程由后端单测覆盖。
test('归档页与统一外壳可用', async ({ page }) => {
  await page.goto('/')
  const nav = page.locator('.hub-nav')
  await expect(nav.getByRole('button', { name: '归档' })).toBeVisible()
  await expect(nav.getByRole('button', { name: '热门' })).toBeVisible()
  await expect(nav.getByRole('button', { name: '下载' })).toBeVisible()
  await expect(nav.getByRole('button', { name: '设置' })).toBeVisible()

  const health = await page.evaluate(async () => {
    const response = await fetch('/api/health')
    return { status: response.status, body: await response.json() }
  })
  expect(health.status).toBe(200)
  expect(health.body.ok).toBe(true)

  const videos = await page.evaluate(async () => {
    const response = await fetch('/api/archive/videos')
    return { status: response.status, body: await response.json() }
  })
  expect(videos.status).toBe(200)
  expect(Array.isArray(videos.body.videos)).toBe(true)
})

test('从热门行进入归档详情（跨模块联动）', async ({ page }) => {
  await page.goto('/hot')
  const first = page.locator('.video-list .row').first()
  await expect(first).toBeVisible({ timeout: 30_000 })
  const href = await first.getAttribute('href')
  const bvid = href?.match(/BV[0-9A-Za-z]{10}/)?.[0]
  expect(bvid).toBeTruthy()
  await page.goto(`/video/${bvid}`)
  await expect(page.getByText('下载本视频')).toBeVisible()
})
