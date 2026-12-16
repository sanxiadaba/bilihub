import type { ReactNode } from "react";

export type ModuleKey = "archive" | "hot" | "download" | "settings";

const NAV: Array<{ key: ModuleKey; label: string; href: string }> = [
  { key: "archive", label: "归档", href: "/" },
  { key: "hot", label: "热门", href: "/hot" },
  { key: "download", label: "下载", href: "/download" },
  { key: "settings", label: "设置", href: "/settings" },
];

export function AppShell({ active, children }: { active: ModuleKey; children: ReactNode }) {
  function navigate(href: string) {
    window.history.pushState({}, "", href);
    window.dispatchEvent(new PopStateEvent("popstate"));
  }
  return (
    <div className="app-shell">
      <aside className="app-nav" aria-label="模块导航">
        <div className="app-brand">B站工具箱</div>
        <nav>
          {NAV.map((item) => (
            <button
              key={item.key}
              type="button"
              className={item.key === active ? "active" : ""}
              aria-current={item.key === active ? "page" : undefined}
              onClick={() => navigate(item.href)}
            >
              {item.label}
            </button>
          ))}
        </nav>
      </aside>
      <main className="app-content">{children}</main>
    </div>
  );
}
