import { useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import {
  BarChart, Bar, XAxis, YAxis, CartesianGrid, Tooltip, ResponsiveContainer,
  PieChart, Pie, Cell, Legend,
} from 'recharts'
import {
  Users, Bus, Map, UserCircle,
  Calendar, ArrowUpRight, Navigation,
} from 'lucide-react'
import { useNavigate } from 'react-router-dom'
import { getDashboard } from '../../api/dashboard'
import { KpiCard } from '../../components/ui/Card'
import { LoadingSpinner } from '../../components/ui/LoadingSpinner'
import { useTheme } from '../../context/ThemeContext'

const PIE_COLORS = ['#10B981', '#F97316']

const QUICK_ACTIONS = [
  { label: 'Live Fleet Map', path: '/admin/live-map', color: 'text-sky-600 bg-sky-50 border-sky-100 dark:text-sky-300 dark:bg-sky-500/10 dark:border-sky-500/20', icon: Navigation },
  { label: 'Students', path: '/admin/students', color: 'text-indigo-600 bg-indigo-50 border-indigo-100 dark:text-indigo-300 dark:bg-indigo-500/10 dark:border-indigo-500/20', icon: Users },
  { label: 'Parents', path: '/admin/parents', color: 'text-purple-600 bg-purple-50 border-purple-100 dark:text-purple-300 dark:bg-purple-500/10 dark:border-purple-500/20', icon: UserCircle },
  { label: 'Buses', path: '/admin/buses', color: 'text-amber-600 bg-amber-50 border-amber-100 dark:text-amber-300 dark:bg-amber-500/10 dark:border-amber-500/20', icon: Bus },
  { label: 'Routes', path: '/admin/routes', color: 'text-emerald-600 bg-emerald-50 border-emerald-100 dark:text-emerald-300 dark:bg-emerald-500/10 dark:border-emerald-500/20', icon: Map },
  { label: 'Attendance', path: '/admin/attendance', color: 'text-blue-600 bg-blue-50 border-blue-100 dark:text-blue-300 dark:bg-blue-500/10 dark:border-blue-500/20', icon: Calendar },
]

export default function Dashboard() {
  const navigate = useNavigate()
  const { isDark } = useTheme()
  const [mobileTab, setMobileTab] = useState<'occupancy' | 'fees' | 'overview'>('occupancy')
  const { data, isLoading, error } = useQuery({
    queryKey: ['dashboard'],
    queryFn: getDashboard,
  })

  if (isLoading) return <LoadingSpinner />
  if (error || !data) {
    return (
      <div className="flex items-center justify-center h-64 text-slate-500 text-sm">
        Failed to load dashboard data. Please try again.
      </div>
    )
  }

  const { stats, route_occupancy, fee_status } = data
  const pieData = [
    { name: 'Paid', value: fee_status.paid },
    { name: 'Pending', value: fee_status.pending },
  ]
  const total = fee_status.paid + fee_status.pending || 1
  const paidPct = Math.round((fee_status.paid / total) * 100)
  const chartTooltipStyle = {
    borderRadius: 10,
    border: isDark ? '1px solid #334155' : '1px solid #E2E8F0',
    backgroundColor: isDark ? '#0F172A' : '#FFFFFF',
    color: isDark ? '#F1F5F9' : '#1E293B',
    fontSize: 12,
    boxShadow: isDark ? '0 8px 24px rgba(0,0,0,0.45)' : '0 4px 12px rgba(0,0,0,0.08)',
  }

  return (
    <div className="space-y-4 md:space-y-6 page-enter">
      {/* Desktop Header (md+) */}
      <div className="hidden md:flex items-end justify-between">
        <div>
          <p className="text-xs font-semibold text-slate-400 uppercase tracking-widest mb-1">Overview</p>
          <h1 className="text-2xl font-bold text-slate-800 dark:text-slate-100">Dashboard</h1>
        </div>
        <div className="text-xs text-slate-400 bg-white dark:bg-slate-900 border border-slate-100 dark:border-slate-800 rounded-xl px-3 py-1.5 shadow-sm">
          {new Date().toLocaleDateString('en-IN', { weekday: 'long', day: 'numeric', month: 'long', year: 'numeric' })}
        </div>
      </div>

      {/* KPI Cards (tight 2x2 on mobile) */}
      <div className="grid grid-cols-2 xl:grid-cols-4 gap-2.5 md:gap-4">
        <KpiCard
          title="Total Students"
          value={stats.total_students}
          icon={<Users size={20} className="text-sky-500 dark:text-sky-400" />}
          iconBg="bg-sky-50 dark:bg-sky-500/15"
          subtitle="Enrolled in transport"
        />
        <KpiCard
          title="Active Buses"
          value={stats.active_buses}
          icon={<Bus size={20} className="text-purple-500 dark:text-purple-400" />}
          iconBg="bg-purple-50 dark:bg-purple-500/15"
          subtitle="On assigned routes"
        />
        <KpiCard
          title="Routes"
          value={stats.designated_routes}
          icon={<Map size={20} className="text-emerald-500 dark:text-emerald-400" />}
          iconBg="bg-emerald-50 dark:bg-emerald-500/15"
          subtitle="Designated routes"
        />
        <KpiCard
          title="Total Parents"
          value={stats.total_parents}
          icon={<UserCircle size={20} className="text-amber-500 dark:text-amber-400" />}
          iconBg="bg-amber-50 dark:bg-amber-500/15"
          subtitle="Registered accounts"
        />
      </div>

      {/* Mobile Segmented Control (<md) */}
      <div className="md:hidden grid grid-cols-3 gap-1 p-1 bg-slate-200/70 dark:bg-slate-800/90 rounded-xl" role="tablist">
        {([
          { id: 'occupancy', label: 'Occupancy' },
          { id: 'fees', label: 'Fees' },
          { id: 'overview', label: 'Overview' },
        ] as const).map((tab) => (
          <button
            key={tab.id}
            type="button"
            role="tab"
            aria-selected={mobileTab === tab.id}
            onClick={() => setMobileTab(tab.id)}
            className={[
              'min-h-[40px] rounded-lg text-xs font-semibold transition-all active:scale-[0.98]',
              mobileTab === tab.id
                ? 'bg-white dark:bg-slate-900 text-slate-800 dark:text-slate-100 shadow-sm'
                : 'text-slate-500 dark:text-slate-400 hover:text-slate-700 dark:hover:text-slate-200',
            ].join(' ')}
          >
            {tab.label}
          </button>
        ))}
      </div>

      {/* Charts */}
      <div className="grid grid-cols-1 xl:grid-cols-3 gap-5">
        {/* Bar Chart */}
        <div
          className={[
            mobileTab === 'occupancy' ? 'block' : 'hidden',
            'md:block xl:col-span-2 min-w-0 bg-white dark:bg-slate-900 rounded-2xl border border-slate-100 dark:border-slate-800 shadow-card p-4 sm:p-6 transition-colors duration-200',
          ].join(' ')}
        >
          <div className="flex flex-col sm:flex-row sm:items-start justify-between gap-2 mb-5">
            <div>
              <h2 className="text-sm font-bold text-slate-700 dark:text-slate-200">Route Occupancy</h2>
              <p className="text-xs text-slate-400 mt-0.5">Students vs capacity per route</p>
            </div>
            <div className="flex items-center gap-4 text-xs text-slate-400">
              <span className="flex items-center gap-1.5">
                <span className="h-2.5 w-2.5 rounded-sm bg-sky-400 inline-block" />
                Students
              </span>
              <span className="flex items-center gap-1.5">
                <span className="h-2.5 w-2.5 rounded-sm bg-slate-200 dark:bg-slate-700 inline-block" />
                Capacity
              </span>
            </div>
          </div>
          {route_occupancy.length === 0 ? (
            <div className="flex items-center justify-center h-[240px] sm:h-[300px] text-slate-400 text-sm">No route data yet</div>
          ) : (
            <div className="w-full min-w-0 h-[240px] sm:h-[300px]">
              <ResponsiveContainer width="100%" height="100%" minWidth={1} minHeight={1}>
                <BarChart data={route_occupancy} barGap={4} barCategoryGap="30%">
                  <CartesianGrid strokeDasharray="3 3" stroke={isDark ? '#1E293B' : '#F1F5F9'} vertical={false} />
                  <XAxis dataKey="route_name" tick={{ fontSize: 11, fill: '#94A3B8' }} axisLine={false} tickLine={false} />
                  <YAxis tick={{ fontSize: 11, fill: '#94A3B8' }} axisLine={false} tickLine={false} width={32} />
                  <Tooltip
                    contentStyle={chartTooltipStyle}
                    cursor={{ fill: isDark ? 'rgba(255,255,255,0.03)' : 'rgba(0,0,0,0.02)' }}
                  />
                  <Bar dataKey="students" name="Students" fill="#38BDF8" radius={[5, 5, 0, 0]} />
                  <Bar dataKey="capacity" name="Capacity" fill={isDark ? '#334155' : '#E2E8F0'} radius={[5, 5, 0, 0]} />
                </BarChart>
              </ResponsiveContainer>
            </div>
          )}
        </div>

        {/* Pie Chart */}
        <div
          className={[
            mobileTab === 'fees' ? 'flex' : 'hidden',
            'md:flex min-w-0 bg-white dark:bg-slate-900 rounded-2xl border border-slate-100 dark:border-slate-800 shadow-card p-4 sm:p-6 flex-col justify-between transition-colors duration-200',
          ].join(' ')}
        >
          <div className="min-w-0">
            <div className="mb-4">
              <h2 className="text-sm font-bold text-slate-700 dark:text-slate-200">Fee Status</h2>
              <p className="text-xs text-slate-400 mt-0.5">Payment collection overview</p>
            </div>
            {/* Stat pills */}
            <div className="grid grid-cols-2 gap-2 mb-4">
              <div className="bg-emerald-50 dark:bg-emerald-500/10 rounded-xl p-3 text-center border border-emerald-100 dark:border-emerald-500/20">
                <p className="text-lg font-bold text-emerald-600 dark:text-emerald-400">{fee_status.paid}</p>
                <p className="text-xs text-emerald-500 dark:text-emerald-400/80 font-medium">Paid</p>
              </div>
              <div className="bg-orange-50 dark:bg-orange-500/10 rounded-xl p-3 text-center border border-orange-100 dark:border-orange-500/20">
                <p className="text-lg font-bold text-orange-500 dark:text-orange-400">{fee_status.pending}</p>
                <p className="text-xs text-orange-400 dark:text-orange-400/80 font-medium">Pending</p>
              </div>
            </div>
            <div className="w-full min-w-0 h-[240px] sm:h-[300px]">
              <ResponsiveContainer width="100%" height="100%" minWidth={1} minHeight={1}>
                <PieChart>
                  <Pie
                    data={pieData}
                    cx="50%"
                    cy="50%"
                    innerRadius={50}
                    outerRadius={75}
                    paddingAngle={3}
                    dataKey="value"
                    strokeWidth={0}
                  >
                    {pieData.map((_entry, index) => (
                      <Cell key={`cell-${index}`} fill={PIE_COLORS[index]} />
                    ))}
                  </Pie>
                  <Legend iconType="circle" iconSize={8} wrapperStyle={{ fontSize: 12, color: isDark ? '#CBD5E1' : '#475569' }} />
                  <Tooltip contentStyle={chartTooltipStyle} />
                </PieChart>
              </ResponsiveContainer>
            </div>
          </div>
          <div className="text-center pt-2 border-t border-slate-100 dark:border-slate-800">
            <p className="text-xl font-bold text-slate-800 dark:text-slate-100">{paidPct}%</p>
            <p className="text-xs text-slate-400">collection rate</p>
          </div>
        </div>
      </div>

      {/* Quick Actions */}
      <div
        className={[
          mobileTab === 'overview' ? 'block' : 'hidden',
          'md:block bg-white dark:bg-slate-900 rounded-2xl border border-slate-100 dark:border-slate-800 shadow-card p-4 sm:p-6 transition-colors duration-200',
        ].join(' ')}
      >
        <div className="flex items-center justify-between mb-4 sm:mb-5">
          <div>
            <h2 className="text-sm font-bold text-slate-700 dark:text-slate-200">Quick Actions</h2>
            <p className="text-xs text-slate-400 mt-0.5">Navigate to any section quickly</p>
          </div>
        </div>
        <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-6 gap-3">
          {QUICK_ACTIONS.map(({ label, path, color, icon: Icon }) => (
            <button
              key={path}
              onClick={() => navigate(path)}
              className={[
                'relative min-h-[76px] flex flex-col items-center justify-center gap-2 p-4 rounded-2xl font-semibold text-xs border transition-all duration-200 active:scale-[0.98] hover:scale-105 hover:shadow-md group',
                color,
              ].join(' ')}
            >
              <Icon size={20} className="transition-transform group-hover:scale-110 duration-200" />
              <span>{label}</span>
              <ArrowUpRight size={12} className="opacity-0 group-hover:opacity-100 transition-opacity absolute top-2 right-2" />
            </button>
          ))}
        </div>
      </div>
    </div>
  )
}
