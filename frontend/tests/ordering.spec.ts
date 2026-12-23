import { randomUUID } from 'node:crypto'
import { expect, test, type Page } from '@playwright/test'

async function signup(page: Page) {
  const email = `browser-${randomUUID()}@example.test`
  const password = 'fresh-browser-test-password'
  await page.getByRole('button', { name: 'Sign in', exact: true }).click()
  await page.getByRole('button', { name: 'Create an account' }).click()
  await page.getByLabel('Email address').fill(email)
  await page.getByLabel('Password', { exact: true }).fill(password)
  await page.getByRole('button', { name: 'Create account', exact: true }).click()
  await expect(page.getByRole('heading', { name: 'Make it yours.' })).toBeVisible()
  await page.getByRole('combobox', { name: 'Diet', exact: true }).selectOption('veg')
  await page.getByLabel('Delivery address').fill('42 Demo Road, Bengaluru')
  await page.getByLabel('Default budget (₹)').fill('900')
  await page.getByRole('button', { name: 'Save preferences' }).click()
  await expect(page.getByRole('heading', { name: 'What are you craving today?' })).toBeVisible()
  return { email, password }
}

test('new account, actual cart, MCP review, explicit approval, tracking and cancellation', async ({ page }) => {
  await page.goto('/')
  const credentials = await signup(page)
  await page.getByRole('button', { name: 'Explore menus', exact: true }).click()
  await page.getByLabel('Dish name').fill('Mysore Masala Dosa')
  await page.getByRole('button', { name: 'Search', exact: true }).click()
  const restaurant = page.locator('.restaurant-card').filter({ hasText: 'Chaat Hub 1' }).first()
  await expect(restaurant).toBeVisible()
  await restaurant.getByRole('button', { name: 'View menu' }).click()
  const dish = page.locator('.dish-card').filter({ hasText: 'Mysore Masala Dosa' }).first()
  await expect(dish).toBeVisible()
  await dish.getByRole('button', { name: 'Add', exact: true }).click()
  const cart = page.getByRole('complementary', { name: 'Your cart' })
  await expect(cart.getByText('1 item', { exact: true })).toBeVisible()
  await cart.getByRole('button', { name: 'Increase Mysore Masala Dosa' }).click()
  await expect(cart.getByText('2 items', { exact: true })).toBeVisible()
  await cart.getByRole('button', { name: 'Decrease Mysore Masala Dosa' }).click()
  await expect(cart.getByText('1 item', { exact: true })).toBeVisible()
  await cart.getByRole('button', { name: 'Review order' }).click()
  const preview = page.getByRole('article', { name: 'Order preview' })
  await expect(preview).toBeVisible()
  await expect(preview.getByText('1 × Mysore Masala Dosa')).toBeVisible()
  await expect(preview.getByText('42 Demo Road', { exact: false })).toBeVisible()
  await expect(page.getByText('Prepare order preview', { exact: true })).toBeVisible()

  const token = await page.evaluate(() => sessionStorage.getItem('twiggy.genie.token'))
  expect(token).toBeTruthy()
  const headers = { Authorization: `Bearer ${token}` }
  const beforeConfirm = await page.request.get('/api/orders', { headers })
  expect(await beforeConfirm.json()).toEqual([])

  await preview.getByRole('button', { name: 'Confirm order' }).click()
  await expect(page.getByText('Place confirmed order', { exact: true })).toBeVisible()
  await page.getByRole('button', { name: 'View order', exact: true }).click()
  const status = page.getByRole('region', { name: 'Order status' })
  await expect(status).toBeVisible()
  await expect(status.getByText('Order placed').first()).toBeVisible()
  await expect(cart.getByText('Your cart is empty')).toBeVisible()
  await status.getByRole('button', { name: 'Cancel order', exact: true }).click()
  await page.getByRole('button', { name: 'Confirm cancellation', exact: true }).click()
  await expect(status.getByText('Cancelled', { exact: true })).toBeVisible()
  await page.getByRole('button', { name: 'All orders' }).click()
  await expect(page.getByRole('heading', { name: 'Order history' })).toBeVisible()
  await expect(page.getByText('Cancelled', { exact: true })).toBeVisible()

  await page.getByRole('button', { name: 'Sign out', exact: true }).click()
  await expect(page.getByRole('button', { name: 'Sign in', exact: true })).toBeVisible()
  const invalidated = await page.request.get('/api/orders', { headers })
  expect(invalidated.status()).toBe(401)
  await page.getByRole('button', { name: 'Sign in', exact: true }).click()
  await page.getByLabel('Email address').fill(credentials.email)
  await page.getByLabel('Password', { exact: true }).fill(credentials.password)
  await page.getByRole('dialog').getByRole('button', { name: 'Sign in', exact: true }).click()
  await page.getByRole('button', { name: 'Order history', exact: true }).click()
  await expect(page.getByText('Cancelled', { exact: true })).toBeVisible()
})

test('mobile navigation, cart and keyboard-accessible prompt handoff', async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 800 })
  await page.goto('/')
  await expect(page.getByRole('heading', { name: 'What are you craving today?' })).toBeVisible()
  await page.getByRole('button', { name: /Vegetarian picks/ }).click()
  await expect(page.getByRole('textbox', { name: 'Message Genie' })).toHaveValue('Find me a vegetarian dinner under ₹300.')
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(390)
  await page.getByRole('button', { name: 'Open cart, 0 items' }).click()
  await expect(page.getByRole('complementary', { name: 'Your cart' })).toBeVisible()
  await page.getByRole('button', { name: 'Close cart', exact: true }).click()
  await page.getByRole('button', { name: 'Open menu', exact: true }).click()
  await expect(page.getByRole('navigation', { name: 'Main navigation' })).toBeVisible()
  await page.keyboard.press('Escape')
  await page.getByRole('button', { name: 'Send message' }).click()
  await expect(page.getByRole('dialog', { name: 'Welcome back' })).toBeVisible()
})

test('guest demo opens in a fresh isolated session', async ({ page }) => {
  await page.goto('/')
  await page.getByRole('button', { name: 'Try demo', exact: true }).click()
  await expect(page.getByRole('button', { name: 'Bengaluru' })).toBeVisible()
  await expect(page.getByText('Avoid peanut', { exact: true })).toBeVisible()
  await page.getByRole('button', { name: 'Order history', exact: true }).click()
  await expect(page.getByText('No orders yet', { exact: true })).toBeVisible()
})

test('compact mobile header keeps the city and cart clear of the brand', async ({ page }) => {
  await page.setViewportSize({ width: 320, height: 720 })
  await page.goto('/')
  await page.getByRole('button', { name: 'Try demo', exact: true }).click()
  const city = page.getByRole('button', { name: 'Bengaluru' })
  await expect(city).toBeVisible()
  const wordmark = page.locator('.topbar .brand-wordmark')
  await expect(wordmark).toHaveCSS('clip-path', 'inset(50%)')
  const brand = await page.locator('.topbar .brand-mark').boundingBox()
  const cityBounds = await city.boundingBox()
  if (!brand || !cityBounds) throw new Error('Expected the brand mark and city controls')
  expect(brand.x + brand.width).toBeLessThan(cityBounds.x)
  await page.getByRole('button', { name: 'Open cart, 0 items' }).click()
  await expect(page.getByRole('complementary', { name: 'Your cart' })).toBeVisible()
})

test('voice recognition fills a draft and unsupported browsers keep text input', async ({ page, browser }) => {
  await page.addInitScript(() => {
    Object.defineProperty(window, 'SpeechRecognition', {
      value: class {
        onresult?: (event: { results: { transcript: string }[][] }) => void
        onend?: () => void
        start() {
          window.setTimeout(() => {
            this.onresult?.({ results: [[{ transcript: 'yes' }]] })
            this.onend?.()
          }, 10)
        }
        stop() {}
        abort() {}
      },
      configurable: true,
    })
  })
  await page.goto('/')
  await page.getByRole('button', { name: 'Try demo', exact: true }).click()
  await page.getByRole('button', { name: 'Dictate message' }).click()
  await expect(page.getByRole('textbox', { name: 'Message Genie' })).toHaveValue('yes')
  await expect(page.getByText('Review your dictated message before sending.')).toBeVisible()
  await expect(page.getByRole('heading', { name: 'What are you craving today?' })).toBeVisible()

  const noVoice = await browser.newPage()
  await noVoice.addInitScript(() => {
    Object.defineProperty(window, 'SpeechRecognition', { value: undefined })
    Object.defineProperty(window, 'webkitSpeechRecognition', { value: undefined })
  })
  await noVoice.goto(new URL('/', page.url()).toString())
  await noVoice.getByRole('button', { name: 'Try demo', exact: true }).click()
  await expect(noVoice.getByRole('button', { name: 'Bengaluru' })).toBeVisible()
  await expect(noVoice.getByRole('button', { name: 'Dictate message' })).toHaveCount(0)
  await noVoice.getByRole('textbox', { name: 'Message Genie' }).fill('What is on the menu?')
  await expect(noVoice.getByRole('button', { name: 'Send message' })).toBeEnabled()
  await noVoice.close()
})

test('current meal suggestions show eligible catalogue dishes', async ({ page }) => {
  await page.goto('/')
  await page.getByRole('button', { name: 'Try demo', exact: true }).click()
  await page.getByRole('button', { name: 'Explore menus', exact: true }).click()
  await page.getByRole('button', { name: 'Suggestions for now' }).click()
  await expect(page.getByRole('heading', { name: /^(Breakfast|Lunch|Snacks|Dinner) picks$/ })).toBeVisible()
  await expect(page.getByRole('button', { name: 'Add', exact: true }).first()).toBeEnabled()
  await page.getByRole('button', { name: 'All menus', exact: true }).click()
  await expect(page.getByRole('button', { name: 'View menu' }).first()).toBeVisible()
})

test('reading a reply aloud passes its visible text to the speech service and can stop', async ({ page }) => {
  const reply = 'Here are the vegetarian lunch options.'
  await page.addInitScript(() => {
    window.speechSynthesis.speak = (utterance) => {
      document.documentElement.dataset.spokenText = utterance.text
      document.documentElement.dataset.speechLanguage = utterance.lang
    }
    window.speechSynthesis.cancel = () => { delete document.documentElement.dataset.spokenText }
  })
  await page.route('**/api/chat', (route) => route.fulfill({
    contentType: 'text/event-stream',
    body: `event: message\ndata: ${JSON.stringify({ text: reply })}\n\nevent: done\ndata: {}\n\n`,
  }))
  await page.goto('/')
  await page.getByRole('button', { name: 'Try demo', exact: true }).click()
  await page.getByRole('textbox', { name: 'Message Genie' }).fill('Show me a vegetarian lunch.')
  await page.getByRole('button', { name: 'Send message' }).click()
  await page.getByRole('button', { name: 'Read response aloud' }).click()
  await expect(page.locator('html')).toHaveAttribute('data-spoken-text', reply)
  await expect(page.locator('html')).toHaveAttribute('data-speech-language', 'en-IN')
  await page.getByRole('button', { name: 'Stop reading' }).click()
  await expect(page.getByRole('button', { name: 'Read response aloud' })).toBeVisible()
  await expect(page.locator('html')).not.toHaveAttribute('data-spoken-text', reply)
})

test('chat recommendations retain search restrictions and MCP details stay expandable', async ({ page }) => {
  const dish = { id: 'D0001', name: 'Mysore Masala Dosa', price: 343, veg_type: 'veg', jain_friendly: false, allergens: [], spice_level: 4 }
  const input = { diet: 'veg', budget: 380, allergens: ['dairy'] }
  const tool = { name: 'search_restaurants', status: 'completed', duration_ms: 22, input,
    output: { restaurants: [{ name: 'Chaat Hub 1', matching_dishes: [dish] }], confirmation_id: 'redact-me' } }
  const reply = 'Try the Mysore Masala Dosa for ₹343. ' + 'a'.repeat(300)
  await page.setViewportSize({ width: 390, height: 800 })
  await page.route('**/api/chat', (route) => route.fulfill({
    contentType: 'text/event-stream',
    body: `event: tool\ndata: ${JSON.stringify(tool)}\n\nevent: message\ndata: ${JSON.stringify({ text: reply })}\n\nevent: done\ndata: {}\n\n`,
  }))
  await page.goto('/')
  await page.getByRole('button', { name: 'Try demo', exact: true }).click()
  await page.getByRole('textbox', { name: 'Message Genie' }).fill('Find a vegetarian meal without dairy under ₹380.')
  await page.getByRole('button', { name: 'Send message' }).click()
  await page.locator('.tool-activity > summary').click()
  await page.locator('.trace-entry > summary').click()
  await expect(page.locator('.trace-entry pre')).toContainText('380')
  await expect(page.locator('.trace-entry pre')).not.toContainText('redact-me')
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(390)
  const request = page.waitForRequest((candidate) => candidate.url().endsWith('/api/cart/items') && candidate.method() === 'POST')
  await page.getByRole('button', { name: 'Add', exact: true }).click()
  expect((await request).postDataJSON().constraints).toEqual(input)
  await expect(page.getByRole('button', { name: 'Open cart, 1 items' })).toBeVisible()
})

test('microphone permission denial preserves an editable draft', async ({ page }) => {
  await page.addInitScript(() => {
    Object.defineProperty(window, 'SpeechRecognition', { configurable: true, value: class {
      onerror?: (event: { error: string }) => void
      onend?: () => void
      start() {
        window.setTimeout(() => { this.onerror?.({ error: 'not-allowed' }); this.onend?.() }, 10)
      }
      stop() {}
      abort() {}
    } })
  })
  await page.goto('/')
  await page.getByRole('button', { name: 'Try demo', exact: true }).click()
  const draft = page.getByRole('textbox', { name: 'Message Genie' })
  await draft.fill('Show me a Jain lunch.')
  await page.getByRole('button', { name: 'Dictate message' }).click()
  await expect(page.getByText(/Microphone permission is unavailable/)).toBeVisible()
  await expect(draft).toHaveValue('Show me a Jain lunch.')
  await expect(page.getByRole('button', { name: 'Send message' })).toBeEnabled()
})
