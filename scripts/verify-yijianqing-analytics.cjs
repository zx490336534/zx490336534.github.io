const assert = require('node:assert/strict');
const { join } = require('node:path');
const { chromium } = require('playwright-core');

const product = '/yijianqing/';
const article = '/article/yijianqing-furniture-layout.html';
const code = '/images/yijianqing-mp-code.jpg';

async function verify(browser, path, source, privacy, host = 'www.zhongxin.website') {
  const page = await browser.newPage({ serviceWorkers: 'block' });
  await page.route('**/*', route => {
    const url = new URL(route.request().url());
    if (url.hostname !== host || ![path, '/js/site-analytics.js'].includes(url.pathname)) return route.abort();
    const file = url.pathname.endsWith('/') ? url.pathname + 'index.html' : url.pathname;
    return route.fulfill({ path: join(__dirname, '..', file) });
  });
  await page.addInitScript(pref => {
    if (pref) Object.defineProperty(navigator, pref, { value: pref === 'doNotTrack' ? '1' : true });
    window.events = [];
    window.fetch = async (url, options) => {
      if (url === 'https://gateway.umami.is/api/send') window.events.push(options);
      return new Response();
    };
  }, privacy);
  await page.goto('https://' + host + path + '?secret=1#private', { referer: 'https://example.org/private?secret=2' });
  assert.equal(await page.locator('#site-analytics').count(), 1);
  const expected = [[undefined, undefined]];
  async function click(destination, name, placements) {
    const links = page.locator('a[href="' + destination + '"]');
    assert.equal(await links.count(), placements.length);
    for (const [index, placement] of placements.entries()) {
      await links.nth(index).evaluate(link => {
        link.search = '?secret=3';
        document.addEventListener('click', e => e.preventDefault(), { once: true });
        (link.querySelector('img') || link).click();
        link.setAttribute('href', link.pathname);
      });
      expected.push([name, { destination, source, placement }]);
    }
  }
  if (path === product) {
    await click(code, 'yijianqing_code_click', ['original']);
    await click(article, 'article_link_click', ['tutorial']);
  } else {
    await click(product, 'yijianqing_entry_click', path === article ? ['cta', 'read_next'] : ['title', 'cta', 'code_preview']);
    if (path === '/') await click(article, 'home_article_click', ['tutorial']);
  }
  const events = await page.evaluate(() => window.events);
  assert.deepEqual(events.map(options => {
    assert.equal(options.credentials, 'omit');
    assert.equal(options.referrerPolicy, 'no-referrer');
    assert.doesNotMatch(options.body, /private|secret/);
    const { type, payload } = JSON.parse(options.body);
    assert.equal(type, 'event');
    assert.equal(payload.url, path);
    assert.equal(payload.referrer, 'https://example.org');
    assert.ok(payload.website);
    return [payload.name, payload.data];
  }), privacy || host === 'localhost' ? [] : expected);
  await page.close();
}

(async () => {
  const browser = await chromium.launch({ channel: 'chrome' });
  try {
    await verify(browser, '/', 'blog_home');
    await verify(browser, '/about/', 'blog_about');
    await verify(browser, product, 'blog_product');
    await verify(browser, article, 'blog_article');
    await verify(browser, product, null, 'doNotTrack');
    await verify(browser, article, null, 'globalPrivacyControl');
    await verify(browser, product, null, null, 'localhost');
  } finally {
    await browser.close();
  }
})();
