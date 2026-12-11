const assert = require('node:assert/strict');
const { execFileSync } = require('node:child_process');
const { chromium } = require('playwright-core');

async function main() {
  const base = new URL(process.argv[2]);
  const browser = await chromium.launch({ channel: 'chrome' });
  try {
    const page = await browser.newPage();
    await page.context().route('**/*', route => new URL(route.request().url()).origin === base.origin
      ? route.continue() : route.abort());
    await page.addInitScript(() => {
      Object.defineProperty(navigator.clipboard, 'writeText', {
        value: async value => { window.copiedExample = value; },
      });
    });
    await page.goto(base.href);
    await page.locator('.search-trigger').click();
    await page.locator('#article-search').fill('Skill');
    await page.locator('#search-results a[href="/article/skill-regression-testing.html"]').click();
    await page.locator('.editorial-evidence dd a').first().click();
    assert.ok(await page.locator('.post-body :target').count());
    await page.goto(new URL('/article/wechat-b60d807fd0df46.html', base).href);
    const panel = page.locator('.code-panel').filter({ hasText: '__radd__' }).first();
    await panel.getByRole('button', { name: '复制代码' }).click();
    await panel.getByRole('button', { name: '已复制' }).waitFor();
    const copied = await page.evaluate(() => window.copiedExample);
    assert.match(copied, /def __radd__\(self, other\):/);
    execFileSync('python3', ['-c', 'import ast, sys; ast.parse(sys.stdin.read())'], { input: copied });

    await page.goto(new URL('/videos/', base).href);
    await page.getByLabel('按片名或系列筛选视频', { exact: true }).fill('爬取淘宝');
    const matches = page.locator('.vc-index:visible li:visible .vc-index-play');
    assert.equal(await matches.count(), 1);
    assert.match(await matches.first().getAttribute('href'), /^\/videos\/series\/.+\/\?episode=44218b5c$/);
    await matches.first().click();
    const articleLink = page.locator('[data-player-article]');
    await articleLink.waitFor({ state: 'visible' });
    assert.equal(await articleLink.getAttribute('href'), '/article/44218b5c.html');
    // Only stand-alone chapter transcripts receive their own link in the player.
    assert.equal(await page.locator('[data-player-transcript]').isHidden(), true);
    const [article] = await Promise.all([page.waitForEvent('popup'), articleLink.click()]);
    await article.waitForURL(new URL('/article/44218b5c.html', base).href);
    await article.locator('.article-video .video-transcript summary').click();
    assert.ok(await article.locator('.article-video .video-transcript p:visible').count());
    console.log('Verified copied Python, video filtering, direct playback link and transcript.');
  } finally {
    await browser.close();
  }
}

main().catch(error => { console.error(error); process.exitCode = 1; });
