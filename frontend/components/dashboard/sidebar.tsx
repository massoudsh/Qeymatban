import Link from "next/link";

export function Sidebar({ active = "dashboard" }: { active?: "dashboard" | "valuation" }) {
  return (
    <aside className="sidebar">
      <Link className="sidebarBrand" href="/" aria-label="قیمت‌بان">
        <span className="brandIcon">ق</span>
        <span><strong>قیمت‌بان</strong><small>تصمیم روشن برای ملک</small></span>
      </Link>
      <nav className="sideNav" aria-label="ناوبری پنل">
        <span className="sideLabel">پنل اصلی</span>
        <Link className={active === "dashboard" ? "sideLink active" : "sideLink"} href="/office"><span>⌂</span> نمای کلی</Link>
        <Link className={active === "valuation" ? "sideLink active" : "sideLink"} href="/valuation"><span>⌁</span> ارزش‌گذاری جدید</Link>
        <Link className="sideLink" href="/decision"><span>◈</span> تحلیل بازار</Link>
        <Link className="sideLink" href="/office#history"><span>◷</span> تاریخچه تحلیل‌ها</Link>
      </nav>
    </aside>
  );
}
