import { useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import { CalendarCheck } from 'lucide-react'
import { getAttendance, type AttendanceRecord } from '../../api/attendance'
import { Table, type Column } from '../../components/ui/Table'
import { Badge } from '../../components/ui/Badge'
import { SearchBar } from '../../components/ui/SearchBar'
import { LoadingSpinner } from '../../components/ui/LoadingSpinner'

export default function Attendance() {
  const [search, setSearch] = useState('')

  const { data: records = [], isLoading } = useQuery({
    queryKey: ['attendance', search],
    queryFn: () => getAttendance(search),
  })

  const columns: Column<AttendanceRecord>[] = [
    {
      key: 'date',
      header: 'Date',
      className: 'whitespace-nowrap',
      render: (r) => <span className="font-mono text-xs text-slate-600 dark:text-slate-400 whitespace-nowrap">{r.date}</span>,
    },
    {
      key: 'student_name',
      header: 'Student Name',
      render: (r) => <span className="font-semibold text-slate-800 dark:text-slate-100">{r.student_name}</span>,
    },
    {
      key: 'student_class',
      header: 'Class',
      className: 'whitespace-nowrap',
      render: (r) => <span className="text-slate-600 dark:text-slate-300 whitespace-nowrap">Class {r.student_class}</span>,
    },
    {
      key: 'bus_number',
      header: 'Bus Vehicle',
      className: 'whitespace-nowrap',
      render: (r) => (
        <span className="inline-flex items-center gap-1.5 font-medium text-slate-700 dark:text-slate-200 whitespace-nowrap">
          🚌 {r.bus_number}
        </span>
      ),
    },
    {
      key: 'attendance_status',
      header: 'Status',
      className: 'whitespace-nowrap',
      render: (r) => {
        const status = r.attendance_status || r.status || ''
        const isPresent = status.toLowerCase() === 'present'
        return (
          <Badge variant={isPresent ? 'success' : 'danger'} className="whitespace-nowrap">
            {isPresent ? '✓ Present' : '✗ Absent'}
          </Badge>
        )
      },
    },
  ]

  return (
    <div className="space-y-4 md:space-y-6">
      {/* Desktop Header (md+) — unchanged */}
      <div className="hidden md:flex sm:items-center sm:justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold text-slate-800 dark:text-slate-100 tracking-tight">Student Attendance Records</h1>
          <p className="text-sm text-slate-500 dark:text-slate-400 mt-1">
            Real-time daily boarding and attendance records logged by bus drivers.
          </p>
        </div>
      </div>

      {/* Search Bar */}
      <div className="w-full md:max-w-sm">
        <SearchBar
          value={search}
          onChange={setSearch}
          placeholder="Filter by student or bus number..."
        />
      </div>

      {/* Mobile Card List (<md) */}
      <div className="md:hidden space-y-2.5">
        {isLoading ? (
          <div className="py-12 flex justify-center">
            <LoadingSpinner size="lg" />
          </div>
        ) : records.length === 0 ? (
          <div className="bg-white dark:bg-slate-900 rounded-xl border border-slate-200 dark:border-slate-800 p-8 text-center text-sm text-slate-400 dark:text-slate-500">
            No attendance records found.
          </div>
        ) : (
          records.map((r, idx) => {
            const status = r.attendance_status || r.status || ''
            const isPresent = status.toLowerCase() === 'present'
            return (
              <div
                key={`${r.date}-${r.student_name}-${idx}`}
                className="rounded-xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-3.5 shadow-sm flex items-center justify-between gap-3"
              >
                <div className="min-w-0">
                  <h3 className="font-bold text-sm text-slate-800 dark:text-slate-100 truncate">{r.student_name}</h3>
                  <p className="text-xs text-slate-500 dark:text-slate-400 mt-0.5 truncate">
                    Class {r.student_class} • 🚌 {r.bus_number}
                  </p>
                  <p className="text-[11px] font-mono text-slate-400 dark:text-slate-500 mt-1">{r.date}</p>
                </div>
                <Badge variant={isPresent ? 'success' : 'danger'} className="whitespace-nowrap shrink-0">
                  {isPresent ? '✓ Present' : '✗ Absent'}
                </Badge>
              </div>
            )
          })
        )}
      </div>

      {/* Desktop Table (md+) — unchanged */}
      <div className="hidden md:block">
        {isLoading ? (
          <div className="py-20 flex justify-center">
            <LoadingSpinner size="lg" />
          </div>
        ) : (
          <Table columns={columns} data={records} keyField="date" />
        )}
      </div>
    </div>
  )
}

