import Link from "next/link";
import { ProductDemo } from "../components/product/demo";
import "./product.css";

export default function Home() {
  return <div className="productPage">
    <header className="productNav productWrap">
      <Link className="productBrand" href="/"><span aria-hidden="true">ق</span>قیمت‌بان</Link>
      <nav aria-label="ناوبری سایت"><Link href="/compare">مقایسهٔ ملک</Link><Link href="/office">پنل دفتر</Link><Link className="productAction secondary" href="/decision">تحلیل بازار <span aria-hidden="true">↖</span></Link></nav>
    </header>
    <main className="productWrap">
      <section className="productHero" aria-labelledby="product-title">
        <div className="heroCopy">
          <span className="productEyebrow"><i /> تصمیم‌یار بازار ملک ایران</span>
          <h1 id="product-title">قیمت ملک،<br /><em>با دلیل روشن.</em></h1>
          <p>قبل از خرید، اجاره یا تعیین قیمت، پیشنهادتان را کنار قراردادهای مشابه بگذارید و ببینید بازهٔ قیمت از کجا آمده است.</p>
          <div className="productActions"><a className="productAction" href="#demo">دمو را امتحان کنید <span aria-hidden="true">←</span></a><a href="#film">ویدیوی ۱۰ ثانیه‌ای</a></div>
        </div>
        <div className="heroScene" aria-hidden="true">
          <div className="sceneGrid" /><div className="sceneOrbit" />
          <div className="building"><div className="buildingTop" /><div className="buildingSide" /><div className="buildingFace"><i /><i /><i /><i /><i /><i /></div></div>
          <div className="sceneTile tileTop"><i /> قراردادهای مشابه</div><div className="sceneTile tileBottom"><b>◇</b> بازه، نه عدد قطعی</div>
        </div>
      </section>
      <ProductDemo />
      <section className="productMethod" id="method">
        <div><span className="productEyebrow">روش تحلیل</span><h2>هر داده، در جای درست</h2></div>
        <div className="methodGrid">
          <article><span>۰۱</span><h3>قراردادهای مشابه</h3><p>محله، متراژ، سن بنا، پارکینگ و تازگی معامله تعیین می‌کنند کدام نمونه‌ها بیشتر به ملک شما مربوط‌اند.</p></article>
          <article><span>۰۲</span><h3>قیمت آگهی، نه قیمت معامله</h3><p>پیشنهادهای فروش و اجاره فقط یک نشانه‌اند. بدون قرارداد کافی، موتور بازه اعلام نمی‌کند.</p></article>
          <article><span>۰۳</span><h3>وزن قابل بررسی</h3><p>نتایج تأییدشده نشان می‌دهند برآوردهای هر منبع چقدر به قرارداد نهایی نزدیک بوده‌اند. آمار رسمی برای شناخت روند جدا نمایش داده می‌شود.</p></article>
        </div>
      </section>
      <section className="productFilm" id="film" aria-labelledby="film-title">
        <div><span className="productEyebrow">معرفی کوتاه · ۱۰ ثانیه</span><h2 id="film-title">قیمت‌بان در یک نگاه</h2><p>یک مشاور و یک زوج در آپارتمانی در تهران، بازهٔ قیمت را روی تبلت بررسی می‌کنند. پیام ویدیو: «قیمت ملک، با دلیل روشن».</p></div>
        <video controls playsInline preload="none" poster="/demo/qeymatban-poster.webp" aria-labelledby="film-title">
          <source src="/demo/qeymatban.mp4" type="video/mp4" />
          <a href="/demo/qeymatban.mp4">دریافت ویدیوی معرفی</a>
        </video>
      </section>
    </main>
    <footer className="productFooter productWrap"><Link className="productBrand" href="/">قیمت‌بان</Link><span>تصمیم‌یار ملک؛ نه جایگزین ارزیابی کارشناس.</span></footer>
  </div>;
}
