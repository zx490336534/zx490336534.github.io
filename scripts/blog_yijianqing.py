"""Public mini program introduction, shared by the site and its reading indexes."""

from blog_geo import faq_section

PATH = "/yijianqing/"
TITLE = "一间晴｜微信家居布局小程序，导入户型图试摆家具、看 3D 效果"
SUMMARY = "买床、沙发或餐桌前，在微信里用一间晴试摆。上传户型图或描述房间需求，自动生成家具布局，按尺寸拖动调整，用 2D 看净距、3D 看比例，还能用 AI 美化实景、保存和分享方案。"
CODE = "/images/yijianqing-mp-code.jpg"
COVER = "/images/blog-media/e779e36f477b7c5b8a0b.webp"
ARTICLE = "/article/yijianqing-furniture-layout.html"
GUIDE = "微信扫码或搜索小程序「一间晴」"
QUESTIONS = (
    ("怎样上传户型图生成家具布局？",
     "在首页点「导入户型图」，选图后对照原图检查房间、门窗和墙体。用套内面积或实测净宽校准比例，再看自动摆入的家具，按需要拖动、旋转或替换。"),
    ("没有户型图也能在手机上试摆家具吗？",
     "可以输入「90 平，三室两厅一厨一卫」这类需求生成布局草图，也可以用泡泡图安排各个房间的相邻关系。准备下单时，还要按家中实测尺寸复核。"),
    ("买床前怎么判断衣柜门还能不能打开？",
     "在 2D 平面里选中床，点「调尺寸」，填入床架外沿的实际长宽。把床拖到计划位置，对照床边剩余距离、柜门展开宽度和站人的位置，回到现场再量一次。"),
    ("2D 平面与 3D 家居预览怎么切换？",
     "点画布左下角的「3D」就能旋转查看家具和房间的比例，点「2D」回到平面图。判断过道还剩多宽时，看平面上的尺寸标注更直接。"),
    ("小户型空间规划，餐桌摆得下就够了吗？",
     "再试一下椅子拉开后人能不能经过。保留餐椅，分别试摆长桌和圆桌，把门边、餐椅背后和通往厨房的路线一起看。"),
    ("AI 美化和 3D 预览有什么区别？",
     "3D 预览展示当前布局的空间关系。AI 美化用来参考墙面、地板、家具的风格搭配，可以先看内置示例。生成前请查看页面的次数和费用提示，尺寸仍以实测为准。"),
    ("试好的方案能发给家人吗？",
     "保存布局后，点画布右上角的「分享」，把同一份方案发给家人。讨论时可以对照家具尺寸、开门方向和通行位置，再回到方案调整。"),
)


def card():
    return f'''<section class="qing-card" aria-labelledby="qing-title">
      <div><p class="work-kind">独立产品 · 微信小程序</p>
        <h2 id="qing-title"><a href="{PATH}">一间晴</a></h2>
        <p>沙发摆下了，门还能开吗？导入户型图，按实际尺寸试摆家具，用 2D 量净距，切到 3D 看房间比例。</p>
        <a class="qing-more" href="{PATH}">查看试摆示例与小程序码 →</a>
      </div>
      <a href="{PATH}" aria-label="查看一间晴小程序大码"><img class="qing-code" src="{CODE}" alt="一间晴微信小程序码" width="430" height="430" loading="lazy" decoding="async"></a>
    </section>'''


def page():
    return f'''<article class="qing">
    <header class="qing-hero">
      <div>
        <p class="qing-label">微信小程序　／　家居布局</p>
        <h1>一间晴</h1>
        <p class="qing-lead">买家具前，先在手机上摆一遍。</p>
        <p>上传户型图，或说说想要几个房间。一间晴会先排好常用家具，你可以拖动、旋转、调尺寸，再切到 3D 看看家里走动是否方便。</p>
        <div class="qing-start">
          <a href="{CODE}" aria-label="查看一间晴小程序码原图"><img class="qing-code" src="{CODE}" alt="一间晴微信小程序码" width="430" height="430" fetchpriority="high"></a>
          <div><strong>{GUIDE}</strong><p>还没量房？从首页的「体验两居室示例」开始。</p></div>
        </div>
      </div>
      <figure class="qing-views">
        <img src="/images/blog-media/68f0864f74055aea3a11.webp" alt="一间晴平面图中选中 280 × 170 厘米的转角沙发，门边净距 105 厘米" width="436" height="888">
        <img src="/images/blog-media/8fb893e44299b91a471b.webp" alt="同一间客厅切换到 3D，查看沙发、茶几和电视柜的相对位置" width="436" height="888">
        <figcaption>同一间客厅　·　2D 看门边净距，3D 看家具比例</figcaption>
      </figure>
    </header>
    <section class="qing-scenes" aria-labelledby="qing-scenes-title">
      <h2 id="qing-scenes-title">小户型放一张转角沙发，怎么试？</h2>
      <div>
        <section><h3>先校准房间</h3><p>导入户型图后，对照原图检查开门位置。选一面量过的墙，用净宽标定比例，让图上的距离有参照。</p></section>
        <section><h3>再看门边还剩多少</h3><p>示例里的沙发是 280 × 170 厘米，门边还剩 105 厘米。换成你看中的款式，拖动试摆，留出开门、转身和通行的空间。</p></section>
        <section><h3>把两种摆法给家人看</h3><p>在 3D 里换个角度看过道，保存并分享方案。想看材质和光线怎么搭配，再用 AI 实景美化做风格参考。</p></section>
      </div>
      <a class="qing-more" href="{ARTICLE}">看完整图文教程，试试把长桌换成圆桌 →</a>
    </section>
    {faq_section(QUESTIONS)}
  </article>'''


def application(site, author):
    url = site + PATH
    return {"@type": "SoftwareApplication", "@id": url + "#app", "name": "一间晴",
            "url": url, "mainEntityOfPage": url, "inLanguage": "zh-CN",
            "operatingSystem": "WeChat Mini Program", "applicationCategory": "LifestyleApplication",
            "description": SUMMARY, "image": site + COVER, "author": author,
            "publisher": {"@id": author["@id"]}, "isPartOf": {"@id": site + "/#website"},
            "featureList": ["户型图导入", "自动布局", "家具拖拽与尺寸调整", "2D 平面", "3D 预览", "AI 实景美化", "方案保存和分享"]}
