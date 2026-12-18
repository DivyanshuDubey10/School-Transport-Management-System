import { useState } from 'react'
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query'
import { Check, X, CheckCheck, Phone, MapPin, Calendar } from 'lucide-react'
import {
  getDriverStudents,
  markAttendance,
  type StudentForDriver,
} from '../../api/attendance'
import { Button } from '../../components/ui/Button'
import { Badge } from '../../components/ui/Badge'
import { LoadingSpinner } from '../../components/ui/LoadingSpinner'
import { useToast } from '../../components/ui/Toast'

export default function DriverStudents() {
  const qc = useQueryClient()
  const { showToast } = useToast()

  const todayStr = new Date().toISOString().split('T')[0]
  const [selectedDate, setSelectedDate] = useState<string>(todayStr)
  // Local state for tracking marked attendance statuses
  const [statusMap, setStatusMap] = useState<Record<number, 'Present' | 'Absent'>>({})

  const { data: students = [], isLoading } = useQuery({
    queryKey: ['driver-students'],
    queryFn: getDriverStudents,
  })

  const markMut = useMutation({
    mutationFn: markAttendance,
    onSuccess: () => {
      showToast('Attendance recorded successfully', 'success')
      qc.invalidateQueries({ queryKey: ['driver-students'] })
    },
    onError: () => {
      showToast('Failed to record attendance', 'error')
    },
  })

  const handleMarkOne = (studentId: number, status: 'Present' | 'Absent') => {
    setStatusMap((prev) => ({ ...prev, [studentId]: status }))
    markMut.mutate({
      date: selectedDate,
      records: [{ student_id: studentId, status }],
    })
  }

  const handleMarkAllPresent = () => {
    const newStatuses: Record<number, 'Present'> = {}
    const records = students.map((s) => {
      newStatuses[s.student_id] = 'Present'
      return { student_id: s.student_id, status: 'Present' }
    })
    setStatusMap((prev) => ({ ...prev, ...newStatuses }))
    markMut.mutate({
      date: selectedDate,
      records,
    })
  }

  return (
    <div className="space-y-4 md:space-y-6">
      {/* Desktop Header (md+) — unchanged */}
      <div className="hidden md:flex lg:items-center justify-between gap-4 bg-gradient-to-r from-slate-900 to-slate-800 p-6 rounded-2xl text-white shadow-sm">
        <div className="min-w-0">
          <span className="text-xs uppercase tracking-wider text-amber-400 font-semibold">
            Driver Operations Portal
          </span>
          <h1 className="text-2xl font-bold mt-1">My Route Students</h1>
          <p className="text-sm text-slate-300 mt-1">
            Mark daily transport boarding status for students assigned to your bus.
          </p>
        </div>
        <div className="flex items-center gap-3 shrink-0">
          <div className="flex items-center gap-2 bg-slate-800 border border-slate-700 px-3 py-1.5 rounded-lg text-sm">
            <Calendar size={15} className="text-slate-400 shrink-0" />
            <input
              type="date"
              className="bg-transparent text-white text-xs font-semibold focus:outline-none"
              value={selectedDate}
              onChange={(e) => setSelectedDate(e.target.value)}
            />
          </div>
          <Button
            onClick={handleMarkAllPresent}
            disabled={markMut.isPending || students.length === 0}
            className="bg-emerald-600 hover:bg-emerald-500 text-white flex items-center gap-1.5 whitespace-nowrap"
          >
            <CheckCheck size={16} />
            Mark All Present
          </Button>
        </div>
      </div>

      {/* Mobile Compact Sticky Filter Bar (<md) */}
      <div className="md:hidden sticky top-[calc(3.5rem+env(safe-area-inset-top))] z-10 -mx-3 px-3 py-2.5 bg-bg-main/95 dark:bg-slate-950/95 backdrop-blur-md border-b border-slate-200/70 dark:border-slate-800 space-y-2 transition-colors duration-200">
        <div className="flex items-center gap-2">
          <div className="min-h-[42px] flex-1 min-w-0 flex items-center gap-2 bg-slate-900 dark:bg-slate-900 border border-transparent dark:border-slate-700 text-white px-3 py-1.5 rounded-xl">
            <Calendar size={14} className="text-amber-400 shrink-0" />
            <input
              type="date"
              className="bg-transparent text-white text-base font-semibold focus:outline-none flex-1 min-w-0"
              value={selectedDate}
              onChange={(e) => setSelectedDate(e.target.value)}
            />
          </div>
          <Button
            size="sm"
            onClick={handleMarkAllPresent}
            disabled={markMut.isPending || students.length === 0}
            className="min-h-[42px] px-3 bg-emerald-600 hover:bg-emerald-500 text-white flex items-center gap-1.5 whitespace-nowrap shrink-0"
          >
            <CheckCheck size={15} />
            All Present
          </Button>
        </div>
        <div className="flex items-center justify-between text-[11px] text-slate-500 dark:text-slate-400 px-0.5">
          <span className="font-semibold uppercase tracking-wider">{students.length} Allocated Students</span>
          <span>Tap Present / Absent to log</span>
        </div>
      </div>

      {/* Student List */}
      {isLoading ? (
        <div className="py-20 flex justify-center">
          <LoadingSpinner size="lg" />
        </div>
      ) : students.length === 0 ? (
        <div className="bg-white dark:bg-slate-900 rounded-xl border border-slate-200 dark:border-slate-800 p-10 md:p-12 text-center">
          <h3 className="text-base font-semibold text-slate-700 dark:text-slate-200">No students found</h3>
          <p className="text-sm text-slate-500 dark:text-slate-400 mt-1">
            No students are currently allocated to this bus route.
          </p>
        </div>
      ) : (
        <>
          {/* Mobile One-Tap Cards (<md) */}
          <div className="md:hidden space-y-2.5">
            {students.map((s) => {
              const currentStatus = statusMap[s.student_id]
              return (
                <div
                  key={s.student_id}
                  className="rounded-xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-3.5 shadow-sm space-y-2.5 transition-colors duration-200"
                >
                  <div className="flex items-start justify-between gap-2">
                    <div className="min-w-0">
                      <div className="flex items-center gap-2">
                        <h3 className="font-bold text-slate-800 dark:text-slate-100 text-sm truncate">{s.student_name}</h3>
                        <span className="text-[11px] bg-slate-100 dark:bg-slate-800 text-slate-600 dark:text-slate-300 px-2 py-0.5 rounded font-medium whitespace-nowrap shrink-0">
                          Class {s.student_class}
                        </span>
                      </div>
                      <p className="text-xs text-slate-600 dark:text-slate-400 flex items-center gap-1 mt-1 truncate">
                        <MapPin size={12} className="text-sky-500 shrink-0" />
                        <span className="truncate">{s.pickup_point || 'Not specified'}</span>
                      </p>
                    </div>
                    {currentStatus && (
                      <Badge variant={currentStatus === 'Present' ? 'success' : 'danger'} className="whitespace-nowrap shrink-0">
                        {currentStatus}
                      </Badge>
                    )}
                  </div>

                  {s.phone && (
                    <a
                      href={`tel:${s.phone}`}
                      className="inline-flex items-center gap-1 text-xs font-medium text-sky-600 dark:text-sky-400"
                    >
                      <Phone size={12} />
                      {s.phone} ({s.parent_name || 'Parent'})
                    </a>
                  )}

                  <div className="grid grid-cols-2 gap-2 pt-1">
                    <button
                      type="button"
                      onClick={() => handleMarkOne(s.student_id, 'Present')}
                      className={[
                        'min-h-[44px] rounded-xl text-xs font-bold flex items-center justify-center gap-1.5 border transition-all active:scale-[0.98]',
                        currentStatus === 'Present'
                          ? 'bg-emerald-600 border-emerald-600 text-white shadow-sm'
                          : 'bg-slate-50 dark:bg-slate-800 border-slate-200 dark:border-slate-700 text-slate-700 dark:text-slate-200 hover:border-emerald-500 hover:text-emerald-600',
                      ].join(' ')}
                    >
                      <Check size={15} />
                      Present
                    </button>
                    <button
                      type="button"
                      onClick={() => handleMarkOne(s.student_id, 'Absent')}
                      className={[
                        'min-h-[44px] rounded-xl text-xs font-bold flex items-center justify-center gap-1.5 border transition-all active:scale-[0.98]',
                        currentStatus === 'Absent'
                          ? 'bg-rose-600 border-rose-600 text-white shadow-sm'
                          : 'bg-slate-50 dark:bg-slate-800 border-slate-200 dark:border-slate-700 text-slate-700 dark:text-slate-200 hover:border-rose-500 hover:text-rose-600',
                      ].join(' ')}
                    >
                      <X size={15} />
                      Absent
                    </button>
                  </div>
                </div>
              )
            })}
          </div>

          {/* Desktop List (md+) */}
          <div className="hidden md:block bg-white dark:bg-slate-900 rounded-xl border border-slate-200 dark:border-slate-800 shadow-sm overflow-hidden transition-colors duration-200">
            <div className="p-4 border-b border-slate-100 dark:border-slate-800 flex flex-wrap items-center justify-between gap-2">
              <span className="text-xs font-bold text-slate-400 uppercase tracking-wider">
                {students.length} Allocated Students
              </span>
              <span className="text-xs text-slate-500 dark:text-slate-400 whitespace-nowrap">Trip Date: {selectedDate}</span>
            </div>

            <div className="divide-y divide-slate-100 dark:divide-slate-800">
              {students.map((s) => {
                const currentStatus = statusMap[s.student_id]
                return (
                  <div
                    key={s.student_id}
                    className="p-5 flex items-center justify-between gap-4 hover:bg-slate-50/70 dark:hover:bg-slate-800/40 transition-colors"
                  >
                    {/* Student & Stop info */}
                    <div className="space-y-1 min-w-0">
                      <div className="flex flex-wrap items-center gap-2">
                        <span className="font-bold text-slate-800 dark:text-slate-100 text-base break-words">{s.student_name}</span>
                        <span className="text-xs bg-slate-100 dark:bg-slate-800 text-slate-600 dark:text-slate-300 px-2 py-0.5 rounded font-medium whitespace-nowrap">
                          Class {s.student_class}
                        </span>
                      </div>
                      <div className="flex flex-wrap items-center gap-x-4 gap-y-1.5 text-xs text-slate-500 dark:text-slate-400">
                        <span className="flex items-center gap-1 text-slate-700 dark:text-slate-300 font-medium">
                          <MapPin size={13} className="text-sky-500 shrink-0" />
                          Stop: {s.pickup_point || 'Not specified'}
                        </span>
                        {s.phone && (
                          <a
                            href={`tel:${s.phone}`}
                            className="flex items-center gap-1 text-sky-600 dark:text-sky-400 hover:underline whitespace-nowrap"
                          >
                            <Phone size={13} className="shrink-0" />
                            {s.phone} ({s.parent_name || 'Parent'})
                          </a>
                        )}
                      </div>
                    </div>

                    {/* Attendance Actions */}
                    <div className="flex items-center gap-2 shrink-0">
                      {currentStatus && (
                        <Badge variant={currentStatus === 'Present' ? 'success' : 'danger'} className="whitespace-nowrap">
                          {currentStatus}
                        </Badge>
                      )}
                      <Button
                        size="sm"
                        variant={currentStatus === 'Present' ? 'primary' : 'secondary'}
                        onClick={() => handleMarkOne(s.student_id, 'Present')}
                        className={`flex items-center gap-1 ${
                          currentStatus === 'Present'
                            ? 'bg-emerald-600 hover:bg-emerald-700 text-white'
                            : 'hover:border-emerald-500 hover:text-emerald-600 dark:hover:text-emerald-400'
                        }`}
                      >
                        <Check size={14} />
                        Present
                      </Button>
                      <Button
                        size="sm"
                        variant={currentStatus === 'Absent' ? 'danger' : 'secondary'}
                        onClick={() => handleMarkOne(s.student_id, 'Absent')}
                        className={`flex items-center gap-1 ${
                          currentStatus === 'Absent'
                            ? 'bg-rose-600 hover:bg-rose-700 text-white'
                            : 'hover:border-rose-500 hover:text-rose-600 dark:hover:text-rose-400'
                        }`}
                      >
                        <X size={14} />
                        Absent
                      </Button>
                    </div>
                  </div>
                )
              })}
            </div>
          </div>
        </>
      )}
    </div>
  )
}

