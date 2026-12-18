import { Outlet } from 'react-router-dom'
import { Sidebar, type NavItem } from './Sidebar'
import { TopBar } from './TopBar'
import { MobileBottomNav } from './MobileBottomNav'

interface PortalLayoutProps {
  navItems: NavItem[]
  role: string
}

export function PortalLayout({ navItems, role }: PortalLayoutProps) {
  return (
    <div className="min-h-[100dvh] bg-bg-main dark:bg-slate-950 text-slate-800 dark:text-slate-100 overflow-x-clip flex transition-colors duration-200">
      <Sidebar navItems={navItems} role={role} />
      <div className="flex-1 min-w-0 flex flex-col lg:pl-60">
        <TopBar />
        <main className="flex-1 min-w-0 pt-[calc(3.5rem+env(safe-area-inset-top))] lg:pt-14">
          <div className="p-3 sm:p-5 lg:p-6 pb-24 lg:pb-6 max-w-7xl mx-auto page-enter">
            <Outlet />
          </div>
        </main>
      </div>
      <MobileBottomNav role={role} />
    </div>
  )
}
