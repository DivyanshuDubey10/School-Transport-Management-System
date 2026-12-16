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
        className="lg:hidden fixed bottom-0 inset-x-0 z-40 bg-white/95 backdrop-blur-md border-t border-slate-200/80 pb-[env(safe-area-inset-bottom)] shadow-[0_-4px_20px_rgba(15,23,42,0.06)]"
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
                  isActive ? 'text-sky-600' : 'text-slate-500 hover:text-slate-800',
                ].join(' ')
              }
            >
              {({ isActive }) => (
                <>
                  {isActive && (
                    <span className="absolute top-0 w-8 h-0.5 rounded-full bg-sky-500" />
                  )}
                  <span
                    className={[
                      'px-3 py-1 rounded-full transition-colors',
                      isActive ? 'bg-sky-50 text-sky-600' : '',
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
                  ? 'text-sky-600'
                  : 'text-slate-500 hover:text-slate-800',
              ].join(' ')}
            >
              {isMoreRouteActive && (
                <span className="absolute top-0 w-8 h-0.5 rounded-full bg-sky-500" />
              )}
              <span
                className={[
                  'px-3 py-1 rounded-full transition-colors',
                  isMoreRouteActive || sheetOpen ? 'bg-sky-50 text-sky-600' : '',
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
                sheetOpen ? 'text-amber-600' : 'text-slate-500 hover:text-slate-800',
              ].join(' ')}
            >
              <span
                className={[
                  'px-3 py-1 rounded-full transition-colors',
                  sheetOpen ? 'bg-amber-50 text-amber-600' : '',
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
          className="lg:hidden fixed inset-0 z-50 flex items-end bg-slate-950/50 backdrop-blur-[2px]"
          onClick={() => setSheetOpen(false)}
        >
          <div
            className="w-full bg-white rounded-t-2xl shadow-2xl border-t border-slate-100 pb-[max(1rem,env(safe-area-inset-bottom))] max-h-[82dvh] flex flex-col overflow-hidden"
            onClick={(e) => e.stopPropagation()}
          >
            <div className="pt-2.5 pb-1 flex justify-center shrink-0" aria-hidden="true">
              <div className="w-10 h-1 rounded-full bg-slate-300" />
            </div>

            <div className="flex items-center justify-between px-4 py-3 border-b border-slate-100">
              <div className="min-w-0">
                <p className="text-sm font-bold text-slate-800 truncate">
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
                className="min-h-[44px] min-w-[44px] -mr-2 flex items-center justify-center rounded-xl text-slate-400 hover:text-slate-700 hover:bg-slate-100"
              >
                <X size={18} />
              </button>
            </div>

            <div className="p-4 space-y-2 overflow-y-auto">
              {role === 'admin' && (
                <div className="grid grid-cols-2 gap-2.5 pb-2">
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
                            ? 'bg-sky-50 border-sky-200 text-sky-700'
                            : 'bg-slate-50/70 border-slate-200/80 text-slate-700 hover:bg-slate-100',
                        ].join(' ')}
                      >
                        <Icon size={18} className={active ? 'text-sky-600' : 'text-slate-500'} />
                        <span>{label}</span>
                      </button>
                    )
                  })}
                </div>
              )}

              <button
                type="button"
                onClick={() => {
                  setSheetOpen(false)
                  logout()
                }}
                className="w-full min-h-[48px] flex items-center justify-center gap-2 px-4 py-3 rounded-xl bg-red-50 text-red-600 font-semibold text-sm border border-red-100 hover:bg-red-100/80 active:scale-[0.98] transition-all"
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
