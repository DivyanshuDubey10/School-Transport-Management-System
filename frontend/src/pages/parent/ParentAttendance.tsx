import { useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import { CalendarCheck, CheckCircle2, XCircle } from 'lucide-react'
import { getMyChildren } from '../../api/parents'
import { getStudentAttendance, type StudentAttendanceHistory } from '../../api/attendance'
import { Badge } from '../../components/ui/Badge'
import { LoadingSpinner } from '../../components/ui/LoadingSpinner'

export default function ParentAttendance() {
  const { data: children = [], isLoading: loadingChildren } = useQuery({
    queryKey: ['my-children'],
    queryFn: getMyChildren,
  })

  const [selectedChildId, setSelectedChildId] = useState<number | null>(null)

  // Default to first child when data arrives
  const activeChildId =
    selectedChildId !== null
      ? selectedChildId
      : children.length > 0
      ? children[0].id || children[0].student_id
      : null

  const { data: records = [], isLoading: loadingAttendance } = useQuery({
    queryKey: ['attendance-child', activeChildId],
    queryFn: () => (activeChildId ? getStudentAttendance(activeChildId) : Promise.resolve([])),
    enabled: !!activeChildId,
  })

  const activeChild = children.find(
    (c) => (c.id || c.student_id) === activeChildId
  )

  const presentCount = records.filter(
    (r) => r.attendance_status?.toLowerCase() === 'present'
  ).length
  const attendanceRate = records.length > 0 ? Math.round((presentCount / records.length) * 100) : 0

  return (
    <div className="space-y-4 md:space-y-6">
      {/* Desktop Header (md+) — unchanged */}
      <div className="hidden md:block">
        <h1 className="text-2xl font-bold text-slate-800 tracking-tight">Boarding & Attendance Logs</h1>
        <p className="text-sm text-slate-500 mt-1">
          Daily bus boarding records logged by the bus driver.
        </p>
      </div>

      {loadingChildren ? (
        <div className="py-20 flex justify-center">
          <LoadingSpinner size="lg" />
        </div>
      ) : children.length === 0 ? (
        <div className="bg-white rounded-xl border border-slate-200 p-12 text-center">
          <p className="text-sm text-slate-500">No linked children found.</p>
        </div>
      ) : (
        <div className="space-y-6">
          {/* Child selector tabs */}
          <div className="flex items-center gap-2 border-b border-slate-200 pb-2 overflow-x-auto">
            {children.map((c) => {
              const id = c.id || c.student_id
              const isSelected = id === activeChildId
              return (
                <button
                  key={id}
                  onClick={() => setSelectedChildId(id)}
                  className={`min-h-[44px] sm:min-h-0 px-4 py-2 rounded-lg text-sm font-semibold transition-colors flex items-center gap-2 whitespace-nowrap shrink-0 ${
                    isSelected
                      ? 'bg-sky-500 text-white shadow-sm'
                      : 'text-slate-600 hover:bg-slate-100'
                  }`}
                >
                  <span>{c.name || c.student_name}</span>
                  <span
                    className={`text-xs px-2 py-0.5 rounded-full whitespace-nowrap ${
                      isSelected ? 'bg-sky-600 text-white' : 'bg-slate-200 text-slate-600'
                    }`}
                  >
                    Class {c.class_name || c.student_class}
                  </span>
                </button>
              )
            })}
          </div>

          {/* Child stats banner (compact 3-col on mobile so logs stay above fold) */}
          {activeChild && (
            <div className="grid grid-cols-3 gap-2 md:gap-4">
              <div className="bg-white p-3 md:p-4 rounded-xl border border-slate-200 shadow-sm">
                <span className="text-[10px] md:text-xs font-semibold text-slate-400 uppercase block truncate">Rate</span>
                <p className="text-lg md:text-2xl font-bold text-slate-800 mt-0.5 md:mt-1">{attendanceRate}%</p>
                <span className="hidden md:block text-xs text-slate-500 mt-0.5">Last 30 recorded trips</span>
              </div>
              <div className="bg-white p-3 md:p-4 rounded-xl border border-slate-200 shadow-sm">
                <span className="text-[10px] md:text-xs font-semibold text-slate-400 uppercase block truncate">Present</span>
                <p className="text-lg md:text-2xl font-bold text-emerald-600 mt-0.5 md:mt-1">{presentCount}</p>
                <span className="hidden md:block text-xs text-slate-500 mt-0.5">Boarded the bus successfully</span>
              </div>
              <div className="bg-white p-3 md:p-4 rounded-xl border border-slate-200 shadow-sm">
                <span className="text-[10px] md:text-xs font-semibold text-slate-400 uppercase block truncate">Absent</span>
                <p className="text-lg md:text-2xl font-bold text-rose-600 mt-0.5 md:mt-1">{records.length - presentCount}</p>
                <span className="hidden md:block text-xs text-slate-500 mt-0.5">Did not board transport</span>
              </div>
            </div>
          )}

          {/* Records Table */}
          <div className="bg-white rounded-xl border border-slate-200 shadow-sm overflow-hidden">
            <div className="p-4 border-b border-slate-100 flex flex-wrap items-center justify-between gap-2">
              <h3 className="font-semibold text-slate-800 text-sm">
                Attendance Log for {activeChild?.name || activeChild?.student_name}
              </h3>
              <span className="text-xs text-slate-400 whitespace-nowrap">{records.length} records found</span>
            </div>

            {loadingAttendance ? (
              <div className="py-12 flex justify-center">
                <LoadingSpinner size="md" />
              </div>
            ) : records.length === 0 ? (
              <div className="p-8 text-center text-sm text-slate-500">
                No attendance logs found for this student.
              </div>
            ) : (
              <div className="divide-y divide-slate-100">
                {records.map((r, i) => {
                  const isPresent = r.attendance_status?.toLowerCase() === 'present'
                  return (
                    <div
                      key={i}
                      className="px-4 sm:px-5 py-3.5 flex items-center justify-between gap-3 hover:bg-slate-50 transition-colors"
                    >
                      <div className="flex items-center gap-3 min-w-0">
                        <div
                          className={`w-8 h-8 rounded-full flex items-center justify-center shrink-0 ${
                            isPresent ? 'bg-emerald-50 text-emerald-600' : 'bg-rose-50 text-rose-600'
                          }`}
                        >
                          {isPresent ? <CheckCircle2 size={16} /> : <XCircle size={16} />}
                        </div>
                        <div className="min-w-0">
                          <span className="text-sm font-semibold text-slate-800 font-mono whitespace-nowrap">
                            {r.date}
                          </span>
                          <span className="block text-xs text-slate-400">School Bus Transport</span>
                        </div>
                      </div>
                      <Badge variant={isPresent ? 'success' : 'danger'} className="whitespace-nowrap shrink-0">
                        {isPresent ? 'Present' : 'Absent'}
                      </Badge>
                    </div>
                  )
                })}
              </div>
            )}
          </div>
        </div>
      )}
    </div>
  )
}

