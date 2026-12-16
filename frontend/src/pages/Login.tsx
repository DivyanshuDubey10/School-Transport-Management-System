import { useState } from 'react'
import { Navigate } from 'react-router-dom'
import {
  Eye,
  EyeOff,
  Bus,
  ShieldCheck,
  MapPin,
  CalendarCheck,
  Lock,
} from 'lucide-react'
import { useAuth } from '../hooks/useAuth'
import { Button } from '../components/ui/Button'
import { Input } from '../components/ui/Input'

const PORTAL_ROLES = [
  { label: 'School Admin', className: 'bg-sky-500/15 text-sky-300 border-sky-400/20' },
  { label: 'Bus Driver', className: 'bg-amber-500/15 text-amber-300 border-amber-400/20' },
  { label: 'Parent', className: 'bg-emerald-500/15 text-emerald-300 border-emerald-400/20' },
]

const CAPABILITIES = [
  { label: 'Real-Time GPS Route Tracking', Icon: MapPin },
  { label: 'Daily Student Boarding Attendance', Icon: CalendarCheck },
  { label: 'Multi-School Tenant Isolation & Role-Based Access', Icon: ShieldCheck },
]

export default function Login() {
  const { login, token, user } = useAuth()
  const [schoolCode, setSchoolCode] = useState('')
  const [username, setUsername] = useState('')
  const [password, setPassword] = useState('')
  const [showPassword, setShowPassword] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [isLoading, setIsLoading] = useState(false)
  const [errors, setErrors] = useState<{
    schoolCode?: string
    username?: string
    password?: string
  }>({})

  if (token && user) {
    if (user.user_type === 'admin') return <Navigate to="/admin/dashboard" replace />
    if (user.user_type === 'parent') return <Navigate to="/parent/dashboard" replace />
    if (user.user_type === 'driver') return <Navigate to="/driver/students" replace />
  }

  const validate = () => {
    const e: { schoolCode?: string; username?: string; password?: string } = {}
    if (!schoolCode.trim()) e.schoolCode = 'School code is required'
    if (!username.trim()) e.username = 'Username is required'
    if (!password) e.password = 'Password is required'
    setErrors(e)
    return Object.keys(e).length === 0
  }

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault()
    if (!validate()) return
    setError(null)
    setIsLoading(true)
    try {
      await login({
        school_code: schoolCode.trim(),
        username: username.trim(),
        password: password.trim(),
      })
    } catch (err: unknown) {
      const resp = (err as { response?: { status?: number; data?: { detail?: string } } })?.response
      let msg = resp?.data?.detail
      if (!msg) {
        if (!resp) {
          msg = 'Unable to connect to backend server. Please wait a moment and try again.'
        } else if (resp.status === 401) {
          msg = 'Invalid school code, username, or password.'
        } else {
          msg = `Server status ${resp.status}. Please try again.`
        }
      }
      setError(msg)
    } finally {
      setIsLoading(false)
    }
  }

  return (
    <div className="min-h-[100dvh] flex overflow-x-clip bg-white sm:bg-slate-50">
      {/* Left panel — desktop brand showcase (lg+) */}
      <div className="hidden lg:flex lg:w-1/2 relative bg-gradient-to-br from-slate-900 via-slate-800 to-slate-900 flex-col items-center justify-center p-14 overflow-hidden">
        <div className="absolute -top-24 -left-24 w-96 h-96 bg-sky-500/10 rounded-full blur-3xl" />
        <div className="absolute -bottom-24 -right-24 w-96 h-96 bg-blue-500/10 rounded-full blur-3xl" />
        <div className="absolute top-1/2 left-1/2 -translate-x-1/2 -translate-y-1/2 w-[600px] h-[600px] bg-accent/5 rounded-full blur-3xl" />

        <div
          className="absolute inset-0 opacity-[0.03]"
          style={{
            backgroundImage:
              'linear-gradient(rgba(255,255,255,1) 1px, transparent 1px), linear-gradient(90deg, rgba(255,255,255,1) 1px, transparent 1px)',
            backgroundSize: '40px 40px',
          }}
        />

        <div className="relative z-10 max-w-md w-full text-center">
          <div className="flex items-center justify-center mb-6">
            <div className="p-4 bg-accent/10 rounded-2xl border border-accent/20 backdrop-blur-sm">
              <Bus size={40} className="text-accent" />
            </div>
          </div>

          <h1 className="text-5xl font-bold text-white tracking-tight mb-3">
            Neo<span className="text-accent">Yatra</span>
          </h1>
          <p className="text-slate-300 text-base mb-6">
            School Transport Management &amp; Live Fleet Portal
          </p>

          {/* Unified role badges */}
          <div className="flex flex-wrap items-center justify-center gap-2 mb-9">
            {PORTAL_ROLES.map((role) => (
              <span
                key={role.label}
                className={`px-3 py-1 rounded-full text-xs font-semibold border ${role.className}`}
              >
                {role.label}
              </span>
            ))}
          </div>

          {/* Capability list */}
          <div className="flex flex-col gap-3 items-stretch text-left">
            {CAPABILITIES.map(({ label, Icon }) => (
              <div
                key={label}
                className="flex items-center gap-3 bg-white/5 border border-white/10 rounded-2xl px-4 py-3 backdrop-blur-sm"
              >
                <div className="p-1.5 rounded-lg bg-accent/10 text-accent shrink-0">
                  <Icon size={15} />
                </div>
                <span className="text-sm text-slate-200 font-medium">{label}</span>
              </div>
            ))}
          </div>
        </div>

        <div className="absolute bottom-6 text-xs text-slate-500 tracking-wide">
          NeoYatra Transport Platform
        </div>
      </div>

      {/* Right panel — sign-in portal */}
      <div className="flex-1 min-w-0 flex items-center justify-center p-4 sm:p-6 bg-white sm:bg-slate-50">
        <div className="w-full max-w-[440px]">
          {/* Mobile brand header + role strip (<lg) */}
          <div className="lg:hidden mb-4 sm:mb-6 space-y-2.5">
            <div className="flex items-center gap-2.5 min-w-0">
              <div className="p-2 bg-slate-900 rounded-xl shrink-0">
                <Bus size={20} className="text-accent" />
              </div>
              <div className="min-w-0">
                <span className="text-lg font-bold text-slate-800 tracking-tight block leading-tight">
                  Neo<span className="text-accent">Yatra</span>
                </span>
                <p className="text-[11px] text-slate-400">
                  School Transport &amp; Fleet Portal
                </p>
              </div>
            </div>

            <div className="inline-flex items-center gap-1.5 text-[11px] font-semibold text-slate-600 bg-slate-100 border border-slate-200/80 px-3 py-1 rounded-full">
              <span>Admin</span>
              <span className="text-slate-300">·</span>
              <span>Driver</span>
              <span className="text-slate-300">·</span>
              <span>Parent</span>
            </div>
          </div>

          <div className="bg-transparent sm:bg-white rounded-none sm:rounded-3xl shadow-none sm:shadow-lg border-0 sm:border sm:border-slate-100 overflow-hidden">
            <div className="hidden sm:block h-1 bg-gradient-to-r from-accent via-sky-400 to-blue-500" />

            <div className="px-0 py-1 sm:px-8 sm:py-8">
              <h2 className="text-xl sm:text-2xl font-bold text-slate-800 mb-0.5 sm:mb-1">
                Sign in to your portal
              </h2>
              <p className="text-xs sm:text-sm text-slate-400 mb-4 sm:mb-6">
                Enter your institution code and account credentials
              </p>

              {error && (
                <div
                  role="alert"
                  className="mb-4 sm:mb-5 flex items-start gap-3 px-3.5 py-2.5 sm:px-4 sm:py-3 bg-red-50 border border-red-100 rounded-xl"
                >
                  <div className="mt-1 h-2 w-2 rounded-full bg-red-500 shrink-0" />
                  <p className="text-xs sm:text-sm text-red-600 leading-snug">{error}</p>
                </div>
              )}

              <form onSubmit={handleSubmit} className="space-y-3 sm:space-y-4" noValidate>
                <div>
                  <Input
                    label="School Code"
                    type="text"
                    value={schoolCode}
                    onChange={(e) => {
                      setSchoolCode(e.target.value)
                      setErrors((p) => ({ ...p, schoolCode: undefined }))
                    }}
                    placeholder="e.g. SCH001 or DEFAULT"
                    error={errors.schoolCode}
                    autoComplete="organization"
                    autoFocus
                  />
                  {!errors.schoolCode && (
                    <p className="text-[11px] text-slate-400 mt-1">
                      Provided by your school administrator
                    </p>
                  )}
                </div>

                <Input
                  label="Username"
                  type="text"
                  value={username}
                  onChange={(e) => {
                    setUsername(e.target.value)
                    setErrors((p) => ({ ...p, username: undefined }))
                  }}
                  placeholder="Enter your username"
                  error={errors.username}
                  autoComplete="username"
                />

                <Input
                  label="Password"
                  type={showPassword ? 'text' : 'password'}
                  value={password}
                  onChange={(e) => {
                    setPassword(e.target.value)
                    setErrors((p) => ({ ...p, password: undefined }))
                  }}
                  placeholder="Enter your password"
                  error={errors.password}
                  autoComplete="current-password"
                  rightIcon={
                    <button
                      type="button"
                      onClick={() => setShowPassword((v) => !v)}
                      aria-label={showPassword ? 'Hide password' : 'Show password'}
                      className="min-h-[36px] min-w-[36px] flex items-center justify-center -mr-1 focus:outline-none text-slate-400 hover:text-slate-600 transition-colors"
                      tabIndex={-1}
                    >
                      {showPassword ? <EyeOff size={16} /> : <Eye size={16} />}
                    </button>
                  }
                />

                <Button
                  type="submit"
                  variant="primary"
                  size="lg"
                  className="w-full min-h-[48px] mt-1 sm:mt-2"
                  isLoading={isLoading}
                >
                  Sign In
                </Button>
              </form>
            </div>

            {/* Support & Trust Footer (both mobile and desktop) */}
            <div className="mt-4 sm:mt-0 bg-slate-50 px-4 py-3 sm:px-8 sm:py-4 rounded-2xl sm:rounded-none border border-slate-200/70 sm:border-0 sm:border-t sm:border-slate-100 space-y-1 text-xs text-slate-500">
              <p className="flex items-center gap-1.5 font-medium text-slate-600">
                <Lock size={13} className="text-emerald-600 shrink-0" />
                <span>Encrypted session · Tenant-isolated school portal</span>
              </p>
              <p className="text-[11px] text-slate-400 leading-relaxed">
                Need credentials or a password reset? Contact your school transport administrator.
              </p>
            </div>
          </div>
        </div>
      </div>
    </div>
  )
}
