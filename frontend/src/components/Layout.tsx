import React, { useState } from "react";
import { NavLink } from "react-router-dom";
import {
  AlertTriangle,
  BarChart3,
  BookOpen,
  CalendarClock,
  FileDiff,
  FileSearch,
  Home,
  LayoutDashboard,
  Menu,
  MessageSquareQuote,
  Moon,
  Scale,
  Sun,
  Upload,
  X,
} from "lucide-react";
import { useApp } from "@/context/AppContext";
import { ClauseViewer } from "@/components/ClauseViewer";
import { cn } from "@/lib/utils";

const NAV_ITEMS = [
  { to: "/", label: "Home", icon: Home },
  { to: "/upload", label: "Upload", icon: Upload },
  { to: "/overview", label: "Overview", icon: LayoutDashboard },
  { to: "/risks", label: "Risks", icon: AlertTriangle },
  { to: "/contradictions", label: "Contradictions", icon: FileSearch },
  { to: "/compare", label: "Compare", icon: FileDiff },
  { to: "/obligations", label: "Obligations", icon: CalendarClock },
  { to: "/ask", label: "Ask", icon: MessageSquareQuote },
  { to: "/evaluation", label: "Evaluation", icon: BarChart3 },
];

export function Layout({ children }: { children: React.ReactNode }) {
  const { analysis, theme, toggleTheme } = useApp();
  const [mobileOpen, setMobileOpen] = useState(false);

  const sidebarContent = (
    <div className="flex h-full flex-col">
      <div className="flex items-center justify-between px-5 py-5 border-b border-border/80">
        <div className="flex items-center gap-2.5">
          <div className="flex h-9 w-9 items-center justify-center rounded-lg bg-primary text-primary-foreground shadow-sm border border-gold/40">
            <Scale className="h-5 w-5 text-gold" />
          </div>
          <div>
            <div className="font-serif text-lg font-bold tracking-tight leading-none">
              LexiTrace
            </div>
            <div className="text-[10px] uppercase tracking-widest text-muted-foreground mt-1">
              Legal Intelligence
            </div>
          </div>
        </div>
        <button
          type="button"
          className="lg:hidden p-1 text-muted-foreground"
          onClick={() => setMobileOpen(false)}
          aria-label="Close navigation"
        >
          <X className="h-5 w-5" />
        </button>
      </div>

      <nav className="flex-1 overflow-y-auto px-3 py-4 space-y-1">
        {NAV_ITEMS.map(({ to, label, icon: Icon }) => (
          <NavLink
            key={to}
            to={to}
            end={to === "/"}
            onClick={() => setMobileOpen(false)}
            className={({ isActive }) =>
              cn(
                "flex items-center gap-3 rounded-lg px-3 py-2.5 text-sm font-medium transition-all duration-150",
                isActive
                  ? "bg-primary text-primary-foreground shadow-sm"
                  : "text-foreground/80 hover:bg-accent/70 hover:text-foreground"
              )
            }
          >
            <Icon className="h-4 w-4 shrink-0" />
            <span>{label}</span>
            {label === "Risks" && analysis && analysis.risk_counts.High > 0 && (
              <span className="ml-auto rounded-full bg-red-600 px-1.5 py-0.5 text-[10px] font-bold text-white">
                {analysis.risk_counts.High}
              </span>
            )}
            {label === "Contradictions" && analysis && analysis.contradictions.length > 0 && (
              <span className="ml-auto rounded-full bg-amber-600 px-1.5 py-0.5 text-[10px] font-bold text-white">
                {analysis.contradictions.length}
              </span>
            )}
          </NavLink>
        ))}
      </nav>

      <div className="border-t border-border/80 p-4 space-y-3">
        {analysis && (
          <div className="rounded-lg border border-border bg-muted/60 px-3 py-2">
            <div className="flex items-center gap-1.5 text-[11px] font-semibold text-gold uppercase tracking-wider">
              <BookOpen className="h-3 w-3" /> Active File
            </div>
            <p className="text-xs font-medium truncate mt-0.5">{analysis.filename}</p>
            <p className="text-[11px] text-muted-foreground">
              {analysis.clause_count} clauses • {analysis.page_count} pages
            </p>
          </div>
        )}

        <button
          type="button"
          onClick={toggleTheme}
          className="flex w-full items-center justify-between rounded-lg border border-border bg-background px-3 py-2 text-xs font-semibold hover:bg-accent/60 transition-colors cursor-pointer"
        >
          <span>{theme === "dark" ? "Ivory Light Mode" : "Midnight Dark Mode"}</span>
          {theme === "dark" ? <Sun className="h-4 w-4 text-gold" /> : <Moon className="h-4 w-4 text-gold" />}
        </button>

        <p className="text-[10px] leading-snug text-muted-foreground text-center border-t border-border/60 pt-2">
          <strong className="text-foreground/80">Not legal advice.</strong> Automated NLP analysis for review assistance only.
        </p>
      </div>
    </div>
  );

  return (
    <div className="flex min-h-screen bg-background text-foreground">
      {/* Desktop Sidebar */}
      <aside className="hidden lg:block w-64 shrink-0 border-r border-border bg-card sticky top-0 h-screen">
        {sidebarContent}
      </aside>

      {/* Mobile Drawer */}
      {mobileOpen && (
        <div className="fixed inset-0 z-40 lg:hidden flex bg-black/50" onClick={() => setMobileOpen(false)}>
          <aside className="w-64 bg-card h-full shadow-xl" onClick={(e) => e.stopPropagation()}>
            {sidebarContent}
          </aside>
        </div>
      )}

      {/* Main Content */}
      <div className="flex-1 flex flex-col min-w-0">
        <header className="lg:hidden flex items-center justify-between border-b border-border bg-card px-4 py-3 sticky top-0 z-30">
          <button
            type="button"
            onClick={() => setMobileOpen(true)}
            className="p-1.5 rounded-lg hover:bg-accent"
            aria-label="Open menu"
          >
            <Menu className="h-5 w-5" />
          </button>
          <span className="font-serif text-lg font-bold">LexiTrace</span>
          <span className="text-[10px] font-semibold uppercase tracking-wider text-muted-foreground">
            Not legal advice
          </span>
        </header>

        <main className="flex-1 px-5 py-7 md:px-10 md:py-9 max-w-6xl w-full mx-auto">
          {children}
        </main>
      </div>

      <ClauseViewer />
    </div>
  );
}
