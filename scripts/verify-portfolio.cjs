const assert = require('node:assert/strict');
const { join } = require('node:path');
const { chromium } = require('playwright-core');

const base = new URL(process.argv[2]);
const screenshots = process.argv[3];
const routes = ['/', '/about/', '/lab/', '/yijianqing/', '/tools/agent-eval-lab/', '/tools/spec-collab/', '/tools/test-cases/'];

async function checkPage(page, route, width, theme) {
  const location = [route, width, theme].join(' ');
  const response = await page.goto(new URL(route, base).href, { waitUntil: 'networkidle' });
  assert.equal(response.status(), 200, location);
  assert.equal(await page.evaluate(() => document.documentElement.scrollWidth), width, location);
  if (['/', '/about/', '/lab/', '/yijianqing/'].includes(route)) {
    assert.doesNotMatch(await page.locator('body').innerText(), /面试官|简历|履历|直招|求职|应聘|寻找工作机会/, location);
  }
  if (screenshots) {
    const name = (route.split('/').at(-2) || 'home') + '-' + width + '-' + theme;
    await page.screenshot({ path: join(screenshots, name + '.png') });
  }
  if (['/', '/about/', '/yijianqing/'].includes(route)) {
    const code = page.locator('.qing-code');
    await code.scrollIntoViewIfNeeded();
    assert.deepEqual(await code.evaluate(async image => {
      await image.decode();
      return [image.naturalWidth, image.naturalHeight];
    }), [430, 430], location);
    if (route === '/yijianqing/') {
      const first = page.locator('.article-faq details').first();
      await first.locator('summary').click();
      assert.ok(await first.locator('p').isVisible(), location);
      await first.locator('summary').click();
    } else {
      assert.equal(await page.locator('.qing-card h2 a').getAttribute('href'), '/yijianqing/');
    }
    if (screenshots) await page.locator(route === '/yijianqing/' ? '.qing' : '.qing-card').screenshot({
      path: join(screenshots, (route.split('/').at(-2) || 'home') + '-product-' + width + '-' + theme + '.png')
    });
    await page.evaluate(() => window.scrollTo(0, 0));
  }
  if (route === '/') {
    await page.locator('.profile-links a[href="#featured-work"]').click();
    assert.equal(await page.locator('#featured-work:target .work-card').count(), 4);
    assert.equal(await page.locator('#featured-reading li').count(), 8);
  } else if (route === '/about/') {
    await page.locator('.work-profile-links a[href="#background"]').click();
    assert.equal(await page.locator('#background:target #background-title').innerText(), '背景与技术栈');
    assert.deepEqual(await page.locator('.qa-projects a').evaluateAll(links => links.map(a => a.href)), [
      'https://github.com/zx490336534/pytest-mini', 'https://github.com/zx490336534/selenium-po',
    ]);
    await page.locator('.work-profile-links a[href="#contact"]').click();
    await page.locator('[data-copy-email]').click();
    await page.getByText('邮箱已复制').waitFor();
    assert.equal(await page.evaluate(() => window.copiedEmail), '490336534@qq.com');
    await page.evaluate(() => { window.refuseCopy = true; });
    await page.locator('[data-copy-email]').click();
    await page.getByText('复制失败，请选中邮箱地址手动复制。').waitFor();
  } else if (route.startsWith('/tools/')) {
    const link = route === '/tools/agent-eval-lab/' ? (width === 390 ? '.mobile-header' : '.sidebar') : 'nav';
    assert.ok(await page.locator(link + ' a[href="/about/"]').isVisible(), location);
    if (route === '/tools/agent-eval-lab/') {
      if (width === 390) await page.locator('#mobileMenuBtn').click();
      await page.locator('#navList button').nth(1).click();
      assert.ok(await page.locator('#level-2').isVisible());
      if (width === 390) await page.locator('#mobileMenuBtn').click();
      await page.locator('#navList button').nth(2).click();
      assert.ok(await page.locator('#level-3').isVisible());
      const log = page.locator('#reproSimLog');
      const toggle = id => page.locator('label.switch:has(#' + id + ')').click();
      const baseline = await log.innerText();
      assert.match(baseline, /2026-06-04[^\n]*2026-05-27 \(PASS\)/);
      assert.match(baseline, /c11[^\n]*5934 \(PASS\)/);
      await toggle('swTime');
      const drift = await log.innerText();
      assert.match(drift, /模拟日期[^\n]*2026-06-08/);
      assert.match(drift, /2026-05-27[^\n]*2026-06-03/);
      assert.match(drift, /c11[^\n]*5934 \(PASS\)/);
      assert.doesNotMatch(drift, /明天再跑/);
      await toggle('swTime');
      assert.equal(await log.innerText(), baseline);
      await toggle('swReset');
      assert.match(await log.innerText(), /c11[^\n]*5934[^\n]*5974/);
      assert.match(await log.innerText(), /c09[^\n]*2026-05-27 \(PASS\)/);
      await toggle('swReset');
      await toggle('swSerial');
      assert.match(await log.innerText(), /并发冲突/);
      assert.match(await log.innerText(), /c11[^\n]*score=0/);
      await toggle('swSerial');
      assert.equal(await log.innerText(), baseline);
    } else if (route === '/tools/spec-collab/') {
      for (const id of ['suggestion-toggle', 'apply', 'precheck', 'confirm']) await page.locator('#' + id).click();
      await page.locator('#role').selectOption('engineering');
      await page.locator('#confirm').click();
      assert.ok(await page.locator('#download').isEnabled());
      await page.locator('#duration').fill('48');
      await page.locator('#save').click();
      assert.ok(await page.locator('#download').isDisabled());
      assert.equal(await page.locator('.signers [data-confirmed="false"]').count(), 2);
    } else {
      if (width === 390) await page.getByRole('button', { name: 'AI 对话', exact: true }).tap();
      await page.locator('#root textarea:visible').first().waitFor();
    }
  }
  console.log('OK', location);
}

async function main() {
  const browser = await chromium.launch({ channel: 'chrome' });
  const links = new Set();
  const errors = [];
  try {
    for (const width of [1440, 390]) {
      for (const colorScheme of ['light', 'dark']) {
        const page = await browser.newPage({ viewport: { width, height: width === 390 ? 844 : 900 },
          colorScheme, isMobile: width === 390, hasTouch: width === 390 });
        page.setDefaultTimeout(10000);
        page.on('pageerror', error => errors.push([page.url(), error.message]));
        page.on('console', msg => { if (msg.type() === 'error') errors.push([page.url(), msg.text()]); });
        await page.addInitScript(() => {
          Object.defineProperty(navigator, 'clipboard', { value: { writeText: async text => {
            if (window.refuseCopy) throw new Error('denied');
            window.copiedEmail = text;
          } } });
        });
        for (const route of routes) {
          await checkPage(page, route, width, colorScheme);
          const hrefs = await page.locator('a[href]').evaluateAll(nodes => nodes.map(a => a.href));
          for (const href of hrefs) {
            const url = new URL(href);
            if (url.origin === base.origin || url.origin === 'https://www.zhongxin.website') links.add(url.pathname + url.hash);
          }
        }
        await page.close();
      }
    }
    assert.deepEqual(errors, []);
    const plain = await browser.newPage({ javaScriptEnabled: false, viewport: { width: 320, height: 700 } });
    await plain.goto(new URL('/lab/', base).href);
    assert.equal(await plain.evaluate(() => document.documentElement.scrollWidth), 320);
    await plain.goto(new URL('/about/', base).href);
    assert.ok(await plain.locator('#contact a[href="mailto:490336534@qq.com"]').isVisible());
    assert.ok(await plain.locator('[data-copy-email]').isHidden());
    for (const link of links) {
      const url = new URL(link, base);
      const response = await plain.request.get(url.href, { maxRedirects: 0 });
      assert.equal(response.status(), 200, link);
      if (url.hash) assert.ok((await response.text()).includes('id="' + decodeURIComponent(url.hash.slice(1)) + '"'), link);
    }
    console.log('OK: 28 layouts, zero page/console errors, email copy and fallback,', links.size, 'local links including anchors.');
  } finally {
    await browser.close();
  }
}

main().catch(error => { console.error(error); process.exitCode = 1; });
