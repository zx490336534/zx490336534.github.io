const assert = require('node:assert/strict');
const { readFileSync } = require('node:fs');
const { join } = require('node:path');
const { chromium } = require('playwright-core');

const fixture = readFileSync(join(__dirname, 'fixtures/video-series-clip.mp4'));
const base = new URL(process.argv[2]);
const isOld = process.argv.includes('--old');
const topic = '/videos/series/topic-testing/';
const series = '/videos/series/django-api-platform/';
const target = 'promptfoo-agent-regression';
const episode = page => page.locator('[aria-current="true"][data-player-episode]');
const toggle = page => page.locator('[data-autonext]');
const media = page => page.locator('video');

async function main() {
  const executablePath = process.env.CHROMIUM_EXECUTABLE;
  const browser = await chromium.launch(executablePath ? {executablePath} : {channel: 'chrome'});
  async function fresh(width = 1440) {
    const p = await browser.newPage({viewport: {width, height: 900}});
    await p.route('**/*', route => {
      if (route.request().resourceType() === 'media') return route.fulfill({body: fixture, contentType: 'video/mp4'});
      return new URL(route.request().url()).origin === base.origin ? route.continue() : route.abort();
    });
    return p;
  }
  async function open(page, url) {
    await page.goto(new URL(url, base).href);
    await toggle(page).waitFor();
  }
  async function play(page) {
    await media(page).evaluate(v => { v.muted = true; });
    await media(page).evaluate(v => v.play());
  }
  async function advanced(page, slug) {
    await page.waitForFunction(slug => document.querySelector('[aria-current="true"][data-player-episode]')?.dataset.playerEpisode === slug, slug);
  }
  async function ended(page) {
    await page.waitForFunction(() => document.querySelector('video').ended);
  }
  try {
    for (const width of [1440, 390]) {
      const page = await fresh(width);
      await page.goto(new URL('/videos/', base).href);
      await page.locator('.vc-filter input').fill('Promptfoo');
      await page.locator('.vc-index li:visible a').click();
      await toggle(page).waitFor();
      assert.equal(new URL(page.url()).pathname, topic);
      assert.equal(await episode(page).getAttribute('data-player-episode'), target);
      assert.equal(await toggle(page).isChecked(), isOld);
      const next = await page.locator('[data-player-episode]').nth(1).getAttribute('data-player-episode');
      await play(page);
      if (isOld) { await advanced(page, next); await page.close(); continue; }
      await ended(page);
      assert.equal(await episode(page).getAttribute('data-player-episode'), target);
      assert.match(await page.locator('[data-player-status]').textContent(), /本集已播放完毕/);
      await page.locator('[data-next]').click();
      await advanced(page, next);
      await page.goBack();
      await advanced(page, target);
      await toggle(page).check();
      await page.reload();
      assert.equal(await toggle(page).isChecked(), true);
      await play(page);
      await advanced(page, next);
      await open(page, series);
      assert.equal(await toggle(page).isChecked(), true);
      await toggle(page).uncheck();
      await play(page);
      await ended(page);
      assert.equal(await page.locator('[data-player-episode]').first().getAttribute('aria-current'), 'true');
      await page.reload();
      assert.equal(await toggle(page).isChecked(), false);
      await open(page, topic + '?episode=' + target);
      assert.equal(await toggle(page).isChecked(), true, 'series opt-out must not overwrite topic opt-in');
      await toggle(page).uncheck();
      await page.reload();
      assert.equal(await toggle(page).isChecked(), false);
      await page.close();
    }
    if (!isOld) {
      const p = await fresh();
      await p.addInitScript(() => { if (!sessionStorage.getItem('test-seeded')) {localStorage.setItem('blog-video-auto-next', 'on'); sessionStorage.setItem('test-seeded', '1');} });
      await open(p, topic + '?episode=' + target);
      assert.equal(await toggle(p).isChecked(), false, 'old series opt-in must not enable unrelated topic playback');
      await open(p, series);
      assert.equal(await toggle(p).isChecked(), true);
      const entries = p.locator('[data-player-episode]');
      await play(p);
      await advanced(p, await entries.nth(1).getAttribute('data-player-episode'));
      const last = await entries.last().getAttribute('data-player-episode');
      await open(p, series + '?episode=' + last);
      await play(p);
      await ended(p);
      assert.equal(await episode(p).getAttribute('data-player-episode'), last);
      assert.match(await p.locator('[data-player-status]').textContent(), /本系列已播放完毕/);
      assert.equal(await p.locator('[data-next]').isDisabled(), true);
    }
    console.log(isOld ? 'Reproduced unrelated native auto-next from one search result at both widths.' : 'Topic stop, manual next, history, independent opt-in/off and series native auto-next/last stop at both widths passed.');
  } finally { await browser.close(); }
}
main().catch(e => {console.error(e); process.exitCode = 1;});
