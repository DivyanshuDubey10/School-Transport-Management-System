import { useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import { Bus as BusIcon, Phone, MapPin, Search } from 'lucide-react'
import { getBuses, type Bus } from '../../api/buses'
import { Table, type Column } from '../../components/ui/Table'
import { SearchBar } from '../../components/ui/SearchBar'
import { LoadingSpinner } from '../../components/ui/LoadingSpinner'

export default function ParentSchedule() {
  const [search, setSearch] = useState('')

  const { data: buses = [], isLoading } = useQuery({
    queryKey: ['parent-buses', search],
    queryFn: () => getBuses(search),
  })

  const columns: Column<Bus>[] = [
    {
      key: 'bus_number',
      header: 'Bus Vehicle',
      className: 'whitespace-nowrap',
      render: (b) => (
        <span className="font-semibold text-slate-800 dark:text-slate-100 flex items-center gap-2 whitespace-nowrap">
          🚌 {b.bus_number}
        </span>
      ),
    },
    {
      key: 'route_name',
      header: 'Route Path',
      render: (b) => (
        <span className="text-slate-800 dark:text-slate-200 font-medium">
          {b.route_name || <span className="text-slate-400 dark:text-slate-500 italic">Unassigned</span>}
        </span>
      ),
    },
    {
      key: 'driver_name',
      header: 'Driver Profile',
      render: (b) => b.driver_name,
    },
    {
      key: 'driver_phone',
      header: 'Contact Number',
      className: 'whitespace-nowrap',
      render: (b) => (
        <a
          href={`tel:${b.driver_phone}`}
          className="text-sky-600 dark:text-sky-400 hover:underline inline-flex items-center gap-1.5 whitespace-nowrap"
        >
          <Phone size={13} className="shrink-0" />
          {b.driver_phone}
        </a>
      ),
    },
    {
      key: 'capacity',
      header: 'Total Capacity',
      className: 'whitespace-nowrap',
      render: (b) => `${b.capacity} passenger seats`,
    },
  ]

  return (
    <div className="space-y-4 md:space-y-6">
      {/* Desktop Header (md+) — unchanged */}
      <div className="hidden md:block">
        <h1 className="text-2xl font-bold text-slate-800 dark:text-slate-100 tracking-tight">School Fleet & Routes Schedule</h1>
        <p className="text-sm text-slate-500 dark:text-slate-400 mt-1">
          Complete directory of school transport vehicles, assigned travel routes, and driver contacts.
        </p>
      </div>

      {/* Search Bar */}
      <div className="w-full md:max-w-sm">
        <SearchBar
          value={search}
          onChange={setSearch}
          placeholder="Search by bus number, driver, or route..."
        />
      </div>

      {/* Content */}
      {isLoading ? (
        <div className="py-20 flex justify-center">
          <LoadingSpinner size="lg" />
        </div>
      ) : (
        <>
          {/* Mobile Card List (<md) */}
          <div className="md:hidden space-y-2.5">
            {buses.length === 0 ? (
              <div className="bg-white dark:bg-slate-900 rounded-xl border border-slate-200 dark:border-slate-800 p-8 text-center text-sm text-slate-400 dark:text-slate-500">
                No buses found.
              </div>
            ) : (
              buses.map((b) => (
                <div
                  key={b.id || b.bus_id}
                  className="rounded-xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-3.5 shadow-sm space-y-2.5"
                >
                  <div className="flex items-start justify-between gap-2">
                    <div className="min-w-0">
                      <h3 className="font-bold text-sm text-slate-800 dark:text-slate-100 truncate">🚌 {b.bus_number}</h3>
                      <p className="text-xs text-slate-600 dark:text-slate-300 font-medium truncate mt-0.5">
                        {b.route_name || <span className="text-slate-400 dark:text-slate-500 italic">Unassigned Route</span>}
                      </p>
                    </div>
                    <span className="text-[11px] font-semibold bg-slate-100 dark:bg-slate-800 text-slate-600 dark:text-slate-300 px-2.5 py-0.5 rounded-full whitespace-nowrap shrink-0">
                      {b.capacity} seats
                    </span>
                  </div>

                  <div className="flex items-center justify-between gap-2 pt-1.5 border-t border-slate-100 dark:border-slate-800 text-xs">
                    <span className="text-slate-600 dark:text-slate-400 truncate">Driver: <b className="text-slate-800 dark:text-slate-100">{b.driver_name}</b></span>
                    <a
                      href={`tel:${b.driver_phone}`}
                      className="min-h-[40px] px-3 rounded-lg bg-sky-50 dark:bg-sky-950/60 text-sky-700 dark:text-sky-300 font-semibold inline-flex items-center gap-1.5 shrink-0 active:scale-[0.98]"
                    >
                      <Phone size={13} />
                      {b.driver_phone}
                    </a>
                  </div>
                </div>
              ))
            )}
          </div>

          {/* Desktop Table (md+) — unchanged */}
          <div className="hidden md:block">
            <Table columns={columns} data={buses} keyField="bus_id" />
          </div>
        </>
      )}
    </div>
  )
}

