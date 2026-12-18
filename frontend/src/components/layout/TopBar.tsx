import { useLocation } from 'react-router-dom'
import { LogOut, Bell, ChevronRight, Bus } from 'lucide-react'
import { useAuth } from '../../hooks/useAuth'
import { ThemeToggle } from '../ui/ThemeToggle'

interface TopBarProps {
  breadcrumb?: string
}

const roleColors: Record<string, string> = {
  admin: 'bg-sky-500/10 text-sky-600 border-sky-200 dark:bg-sky-500/15 dark:text-sky-300 dark:border-sky-500/30',
  parent: 'bg-emerald-500/10 text-emerald-600 border-emerald-200 dark:bg-emerald-500/15 dark:text-emerald-300 dark:border-emerald-500/30',
  driver: 'bg-amber-500/10 text-amber-600 border-amber-200 dark:bg-amber-500/15 dark:text-amber-300 dark:border-amber-500/30',
}

const mobileTitles: Record<string, string> = {
  '/admin/dashboard': 'Dashboard',
  '/admin/live-map': 'Live Fleet Map',
  '/admin/students': 'Students',
  '/admin/parents': 'Parents',
  '/admin/buses': 'Buses',
  '/admin/routes': 'Routes',
  '/admin/attendance': 'Attendance',
  '/admin/requests': 'Requests',
  '/parent/dashboard': 'Home',
  '/parent/attendance': 'Attendance',
  '/parent/schedule': 'Fleet Schedule',
  '/driver/students': 'My Students',
  '/driver/route-map': 'Live Trip',
}

export function TopBar({ breadcrumb }: TopBarProps) {
  const { user, logout } = useAuth()
  const location = useLocation()

  const segments = location.pathname.split('/').filter(Boolean)
  const formatSegment = (s: string) => s.charAt(0).toUpperCase() + s.slice(1).replace(/-/g, ' ')
  const mobileTitle =
    breadcrumb ??
    mobileTitles[location.pathname] ??
    (segments.length > 0 ? formatSegment(segments[segments.length - 1]) : 'NeoYatra')

  const initials = (user?.name ?? 'U')
    .split(' ')
    .map((n) => n[0])
    .join('')
    .slice(0, 2)
    .toUpperCase()
  const roleBadge = roleColors[user?.user_type ?? ''] ?? 'bg-slate-100 text-slate-600 border-slate-200 dark:bg-slate-800 dark:text-slate-300 dark:border-slate-700'

  return (
    <header className="fixed top-0 left-0 lg:left-60 right-0 pt-[env(safe-area-inset-top)] bg-white/90 dark:bg-slate-900/90 backdrop-blur-md border-b border-slate-100 dark:border-slate-800 z-20 shadow-sm transition-colors duration-200">
      <div className="h-14 flex items-center justify-between gap-2 px-3 sm:px-5 lg:px-6">
        {/* Mobile App Header (<lg) */}
        <div className="flex lg:hidden items-center gap-2.5 min-w-0 flex-1">
          <div className="h-8 w-8 rounded-xl bg-slate-900 dark:bg-sky-500/15 dark:border dark:border-sky-400/20 flex items-center justify-center shrink-0">
            <Bus size={16} className="text-sky-400" />
          </div>
          <div className="min-w-0 flex items-center gap-2">
            <h1 className="text-base font-bold text-slate-800 dark:text-slate-100 truncate">{mobileTitle}</h1>
            {user?.user_type && (
              <span className={`text-[10px] font-semibold px-2 py-0.5 rounded-full border capitalize shrink-0 ${roleBadge}`}>
                {user.user_type}
              </span>
            )}
          </div>
        </div>

        {/* Desktop Breadcrumb (lg+) */}
        <div className="hidden lg:flex items-center gap-1.5 text-sm">
          {segments.map((seg, i) => {
            const isLast = i === segments.length - 1
            return (
              <span key={i} className="flex items-center gap-1.5">
                {i > 0 && <ChevronRight size={12} className="text-slate-300 dark:text-slate-600" />}
                <span className={isLast ? 'font-semibold text-slate-800 dark:text-slate-100' : 'text-slate-400 dark:text-slate-500 capitalize'}>
                  {formatSegment(seg)}
                </span>
              </span>
            )
          })}
        </div>

        {/* Right side */}
        <div className="flex items-center gap-1 lg:gap-2 shrink-0">
          <ThemeToggle />

          {/* Bell */}
          <button
            type="button"
            aria-label="Notifications"
            className="hidden lg:flex p-2 rounded-xl text-slate-400 hover:text-slate-600 hover:bg-slate-100 dark:hover:text-slate-200 dark:hover:bg-slate-800 transition-colors"
          >
            <Bell size={17} />
          </button>

          <div className="hidden lg:block w-px h-6 bg-slate-100 dark:bg-slate-800 mx-1" />

          {/* Avatar + name */}
          <div className="flex items-center gap-2.5">
            <div className="h-8 w-8 rounded-xl bg-gradient-to-br from-accent to-sky-600 flex items-center justify-center shadow-sm shrink-0">
              <span className="text-xs font-bold text-white">{initials}</span>
            </div>
            <div className="hidden lg:block text-left">
              <p className="text-xs font-semibold text-slate-800 dark:text-slate-100 leading-tight">{user?.name ?? 'User'}</p>
              <span className={`inline-block text-[10px] font-semibold px-1.5 py-0.5 rounded-full border capitalize ${roleBadge}`}>
                {user?.user_type}
              </span>
            </div>
          </div>

          <div className="hidden lg:block w-px h-6 bg-slate-100 dark:bg-slate-800 mx-1" />

          {/* Logout */}
          <button
            type="button"
            onClick={logout}
            aria-label="Logout"
            className="min-h-[44px] min-w-[44px] lg:min-h-0 lg:min-w-0 flex items-center justify-center gap-1.5 px-2.5 lg:px-3 py-1.5 text-xs font-medium text-slate-500 dark:text-slate-400 hover:text-danger hover:bg-red-50 dark:hover:bg-rose-500/10 dark:hover:text-rose-400 rounded-xl transition-colors"
          >
            <LogOut size={15} />
            <span className="hidden lg:inline">Logout</span>
          </button>
        </div>
      </div>
    </header>
  )
}
