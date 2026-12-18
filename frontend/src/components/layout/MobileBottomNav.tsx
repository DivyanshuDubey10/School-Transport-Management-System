import { useEffect, useState } from 'react'
import { NavLink, useLocation, useNavigate } from 'react-router-dom'
import {
  LayoutDashboard,
  Navigation,
  Users,
  CalendarCheck,
  MoreHorizontal,
  UserCircle,
  Bus,
  Map,
  FileText,
  LogOut,
  X,
  type LucideIcon,
} from 'lucide-react'
import { useAuth } from '../../hooks/useAuth'
import { ThemeToggle } from '../ui/ThemeToggle'

interface MobileTabItem {
  to: string
  label: string
  Icon: LucideIcon
}

interface MobileBottomNavProps {
  role: string
}

const adminPrimaryTabs: MobileTabItem[] = [
  { to: '/admin/dashboard', label: 'Home', Icon: LayoutDashboard },
  { to: '/admin/live-map', label: 'Fleet', Icon: Navigation },
  { to: '/admin/students', label: 'Students', Icon: Users },
  { to: '/admin/attendance', label: 'Attendance', Icon: CalendarCheck },
]

const adminMoreLinks: MobileTabItem[] = [
  { to: '/admin/parents', label: 'Parents', Icon: UserCircle },
  { to: '/admin/buses', label: 'Buses', Icon: Bus },
  { to: '/admin/routes', label: 'Routes', Icon: Map },
  { to: '/admin/requests', label: 'Requests', Icon: FileText },
]

const parentTabs: MobileTabItem[] = [
  { to: '/parent/dashboard', label: 'Home', Icon: LayoutDashboard },
  { to: '/parent/attendance', label: 'Attendance', Icon: CalendarCheck },
  { to: '/parent/schedule', label: 'Schedule', Icon: Map },
]

const driverTabs: MobileTabItem[] = [
  { to: '/driver/route-map', label: 'Live Trip', Icon: Navigation },
  { to: '/driver/students', label: 'Students', Icon: Users },
]

export function MobileBottomNav({ role }: MobileBottomNavProps) {
  const [sheetOpen, setSheetOpen] = useState(false)
  const location = useLocation()
  const navigate = useNavigate()
  const { user, logout } = useAuth()

  useEffect(() => {
    setSheetOpen(false)
  }, [location.pathname])

  useEffect(() => {
    if (!sheetOpen) return
    const prevOverflow = document.body.style.overflow
    document.body.style.overflow = 'hidden'
    const handleEsc = (e: KeyboardEvent) => {
      if (e.key === 'Escape') setSheetOpen(false)
    }
    window.addEventListener('keydown', handleEsc)
    return () => {
      document.body.style.overflow = prevOverflow
      window.removeEventListener('keydown', handleEsc)
    }
  }, [sheetOpen])

  const tabs =
    role === 'admin' ? adminPrimaryTabs : role === 'driver' ? driverTabs : parentTabs

  const isMoreRouteActive =
    role === 'admin' && adminMoreLinks.some((item) => location.pathname.startsWith(item.to))

  return (
    <>
      <nav
        aria-label="Mobile bottom navigation"
        className="lg:hidden fixed bottom-0 inset-x-0 z-40 bg-white/95 dark:bg-slate-900/95 backdrop-blur-md border-t border-slate-200/80 dark:border-slate-800 pb-[env(safe-area-inset-bottom)] shadow-[0_-4px_20px_rgba(15,23,42,0.06)] dark:shadow-[0_-6px_24px_rgba(0,0,0,0.4)] transition-colors duration-200"
      >
        <div
          className={[
            'grid h-16 px-1',
            role === 'admin' ? 'grid-cols-5' : 'grid-cols-3',
          ].join(' ')}
        >
          {tabs.map(({ to, label, Icon }) => (
            <NavLink
              key={to}
              to={to}
              className={({ isActive }) =>
                [
                  'relative flex flex-col items-center justify-center gap-1 min-h-[48px] rounded-xl text-[11px] font-semibold transition-all active:scale-[0.98]',
                  isActive ? 'text-sky-600 dark:text-sky-400' : 'text-slate-500 dark:text-slate-400 hover:text-slate-800 dark:hover:text-slate-200',
                ].join(' ')
              }
            >
              {({ isActive }) => (
                <>
                  {isActive && (
                    <span className="absolute top-0 w-8 h-0.5 rounded-full bg-sky-500 dark:bg-sky-400" />
                  )}
                  <span
                    className={[
                      'px-3 py-1 rounded-full transition-colors',
                      isActive ? 'bg-sky-50 dark:bg-sky-500/15 text-sky-600 dark:text-sky-400' : '',
                    ].join(' ')}
                  >
                    <Icon size={18} />
                  </span>
                  <span className="truncate max-w-[72px]">{label}</span>
                </>
              )}
            </NavLink>
          ))}

          {role === 'admin' && (
            <button
              type="button"
              onClick={() => setSheetOpen(true)}
              aria-expanded={sheetOpen}
              aria-label="More navigation options"
              className={[
                'relative flex flex-col items-center justify-center gap-1 min-h-[48px] rounded-xl text-[11px] font-semibold transition-all active:scale-[0.98]',
                isMoreRouteActive || sheetOpen
                  ? 'text-sky-600 dark:text-sky-400'
                  : 'text-slate-500 dark:text-slate-400 hover:text-slate-800 dark:hover:text-slate-200',
              ].join(' ')}
            >
              {isMoreRouteActive && (
                <span className="absolute top-0 w-8 h-0.5 rounded-full bg-sky-500 dark:bg-sky-400" />
              )}
              <span
                className={[
                  'px-3 py-1 rounded-full transition-colors',
                  isMoreRouteActive || sheetOpen ? 'bg-sky-50 dark:bg-sky-500/15 text-sky-600 dark:text-sky-400' : '',
                ].join(' ')}
              >
                <MoreHorizontal size={18} />
              </span>
              <span>More</span>
            </button>
          )}

          {role === 'driver' && (
            <button
              type="button"
              onClick={() => setSheetOpen(true)}
              aria-expanded={sheetOpen}
              aria-label="Driver account and logout"
              className={[
                'relative flex flex-col items-center justify-center gap-1 min-h-[48px] rounded-xl text-[11px] font-semibold transition-all active:scale-[0.98]',
                sheetOpen ? 'text-amber-600 dark:text-amber-400' : 'text-slate-500 dark:text-slate-400 hover:text-slate-800 dark:hover:text-slate-200',
              ].join(' ')}
            >
              <span
                className={[
                  'px-3 py-1 rounded-full transition-colors',
                  sheetOpen ? 'bg-amber-50 dark:bg-amber-500/15 text-amber-600 dark:text-amber-400' : '',
                ].join(' ')}
              >
                <UserCircle size={18} />
              </span>
              <span>Account</span>
            </button>
          )}
        </div>
      </nav>

      {/* Slide-up Bottom Sheet (Admin "More" / Driver "Account") */}
      {sheetOpen && (
        <div
          className="lg:hidden fixed inset-0 z-50 flex items-end bg-slate-950/60 backdrop-blur-[2px]"
          onClick={() => setSheetOpen(false)}
        >
          <div
            className="w-full bg-white dark:bg-slate-900 rounded-t-2xl shadow-2xl border-t border-slate-100 dark:border-slate-800 pb-[max(1rem,env(safe-area-inset-bottom))] max-h-[82dvh] flex flex-col overflow-hidden"
            onClick={(e) => e.stopPropagation()}
          >
            <div className="pt-2.5 pb-1 flex justify-center shrink-0" aria-hidden="true">
              <div className="w-10 h-1 rounded-full bg-slate-300 dark:bg-slate-700" />
            </div>

            <div className="flex items-center justify-between px-4 py-3 border-b border-slate-100 dark:border-slate-800">
              <div className="min-w-0">
                <p className="text-sm font-bold text-slate-800 dark:text-slate-100 truncate">
                  {user?.name || 'User'}
                </p>
                <p className="text-xs text-slate-400 capitalize">
                  {user?.user_type || role} Portal
                </p>
              </div>
              <button
                type="button"
                onClick={() => setSheetOpen(false)}
                aria-label="Close menu"
                className="min-h-[44px] min-w-[44px] -mr-2 flex items-center justify-center rounded-xl text-slate-400 hover:text-slate-700 hover:bg-slate-100 dark:hover:text-slate-200 dark:hover:bg-slate-800"
              >
                <X size={18} />
              </button>
            </div>

            <div className="p-4 space-y-2.5 overflow-y-auto">
              {role === 'admin' && (
                <div className="grid grid-cols-2 gap-2.5 pb-1">
                  {adminMoreLinks.map(({ to, label, Icon }) => {
                    const active = location.pathname.startsWith(to)
                    return (
                      <button
                        key={to}
                        type="button"
                        onClick={() => {
                          setSheetOpen(false)
                          navigate(to)
                        }}
                        className={[
                          'min-h-[52px] flex items-center gap-3 px-3.5 py-3 rounded-xl border text-sm font-semibold transition-all active:scale-[0.98] text-left',
                          active
                            ? 'bg-sky-50 border-sky-200 text-sky-700 dark:bg-sky-500/15 dark:border-sky-500/30 dark:text-sky-300'
                            : 'bg-slate-50/70 border-slate-200/80 text-slate-700 hover:bg-slate-100 dark:bg-slate-800/70 dark:border-slate-700/80 dark:text-slate-200 dark:hover:bg-slate-800',
                        ].join(' ')}
                      >
                        <Icon size={18} className={active ? 'text-sky-600 dark:text-sky-400' : 'text-slate-500 dark:text-slate-400'} />
                        <span>{label}</span>
                      </button>
                    )
                  })}
                </div>
              )}

              <div className="flex items-center justify-between px-3.5 py-2.5 rounded-xl bg-slate-50 dark:bg-slate-800/60 border border-slate-200/80 dark:border-slate-700/80">
                <span className="text-xs font-semibold text-slate-600 dark:text-slate-300">Appearance</span>
                <ThemeToggle variant="pill" />
              </div>

              <button
                type="button"
                onClick={() => {
                  setSheetOpen(false)
                  logout()
                }}
                className="w-full min-h-[48px] flex items-center justify-center gap-2 px-4 py-3 rounded-xl bg-red-50 dark:bg-rose-500/10 text-red-600 dark:text-rose-400 font-semibold text-sm border border-red-100 dark:border-rose-500/20 hover:bg-red-100/80 dark:hover:bg-rose-500/20 active:scale-[0.98] transition-all"
              >
                <LogOut size={16} />
                <span>Logout</span>
              </button>
            </div>
          </div>
        </div>
      )}
    </>
  )
}
