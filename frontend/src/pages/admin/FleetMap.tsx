import { useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import { Bus, Navigation, Phone, User, RefreshCw } from 'lucide-react'
import { getFleetTracking, type BusTrackingData } from '../../api/tracking'
import { getErrorAwareRefetchInterval } from '../../api/polling'
import { LiveMap } from '../../components/ui/LiveMap'
import { Badge } from '../../components/ui/Badge'
import { Button } from '../../components/ui/Button'
import { LoadingSpinner } from '../../components/ui/LoadingSpinner'

export default function FleetMap() {
  const [selectedBusId, setSelectedBusId] = useState<number | null>(null)
  const [mobileTab, setMobileTab] = useState<'map' | 'buses'>('map')

  // Fetch all bus locations, refresh every 6 seconds (30s backoff on HTTP 429)
  const { data: fleet, isLoading, refetch, isFetching } = useQuery({
    queryKey: ['fleet-tracking'],
    queryFn: getFleetTracking,
    retry: false,
    refetchInterval: getErrorAwareRefetchInterval(6_000),
    refetchIntervalInBackground: false,
  })

  const buses = fleet?.buses ?? []
  const selectedBus = selectedBusId !== null ? buses.find((b) => b.bus_id === selectedBusId) ?? null : null
  const activeBuses = buses.filter((b) => b.status === 'In Transit' || b.speed > 0)

  const selectedWithCoords =
    selectedBus && selectedBus.has_coordinates && selectedBus.latitude != null && selectedBus.longitude != null
      ? selectedBus
      : null
  const firstActiveWithCoords = activeBuses.find(
    (b) => b.has_coordinates && b.latitude != null && b.longitude != null
  )
  const firstBusWithCoords = buses.find(
    (b) => b.has_coordinates && b.latitude != null && b.longitude != null
  )
  const fallbackWaypoint = selectedBus?.waypoints?.[0] ?? buses.find((b) => b.waypoints?.length > 0)?.waypoints?.[0]

  const hasExplicitCenter = Boolean(
    selectedWithCoords || firstActiveWithCoords || firstBusWithCoords || fallbackWaypoint
  )

  const mapCenter: [number, number] = selectedWithCoords
    ? [selectedWithCoords.latitude!, selectedWithCoords.longitude!]
    : selectedBus && selectedBus.waypoints?.length > 0
    ? [selectedBus.waypoints[0].lat, selectedBus.waypoints[0].lng]
    : firstActiveWithCoords
    ? [firstActiveWithCoords.latitude!, firstActiveWithCoords.longitude!]
    : firstBusWithCoords
    ? [firstBusWithCoords.latitude!, firstBusWithCoords.longitude!]
    : fallbackWaypoint
    ? [fallbackWaypoint.lat, fallbackWaypoint.lng]
    : [28.6139, 77.2090]

  return (
    <div className="space-y-3 lg:space-y-6 page-enter">
      {/* Desktop Header (lg+) */}
      <div className="hidden lg:flex lg:items-center lg:justify-between gap-4">
        <div>
          <div className="flex items-center gap-2 mb-1">
            <span className="text-xs uppercase tracking-wider text-sky-600 dark:text-sky-400 font-bold">
              Live Map
            </span>
            <span className="text-slate-300 dark:text-slate-600">•</span>
            <span className="text-xs font-semibold text-emerald-600 dark:text-emerald-400 flex items-center gap-1.5">
              <span className="h-2 w-2 rounded-full bg-emerald-500 pulse-dot" />
              Live Updates
            </span>
          </div>
          <h1 className="text-2xl font-bold text-slate-800 dark:text-slate-100">Live Bus Tracking</h1>
          <p className="text-xs text-slate-500 dark:text-slate-400 mt-0.5">
            Monitor all school buses, their routes, and current locations in real-time.
          </p>
        </div>

        <div className="flex items-center gap-3">
          <div className="flex items-center gap-2 bg-white dark:bg-slate-900 px-3.5 py-2 rounded-xl border border-slate-200 dark:border-slate-800 shadow-sm text-xs font-medium text-slate-600 dark:text-slate-300">
            <span>On Route: <b className="text-emerald-600 dark:text-emerald-400">{activeBuses.length}</b></span>
            <span className="text-slate-300 dark:text-slate-700">|</span>
            <span>Total Buses: <b className="text-slate-800 dark:text-slate-100">{buses.length}</b></span>
          </div>

          <Button
            size="sm"
            variant="outline"
            onClick={() => refetch()}
            leftIcon={<RefreshCw size={13} className={isFetching ? 'animate-spin text-sky-500' : ''} />}
          >
            Refresh
          </Button>
        </div>
      </div>

      {/* Mobile Compact Header + Segmented Switcher (<lg) */}
      <div className="lg:hidden space-y-2.5">
        <div className="flex items-center justify-between gap-2">
          <div className="flex items-center gap-2 bg-white dark:bg-slate-900 px-3 py-1.5 rounded-xl border border-slate-200 dark:border-slate-800 shadow-sm text-xs font-medium text-slate-600 dark:text-slate-300">
            <span className="h-2 w-2 rounded-full bg-emerald-500 pulse-dot shrink-0" />
            <span>On Route: <b className="text-emerald-600 dark:text-emerald-400">{activeBuses.length}</b>/{buses.length}</span>
          </div>

          <Button
            size="sm"
            variant="outline"
            onClick={() => refetch()}
            leftIcon={<RefreshCw size={13} className={isFetching ? 'animate-spin text-sky-500' : ''} />}
            className="min-h-[40px]"
          >
            Refresh
          </Button>
        </div>

        <div className="grid grid-cols-2 gap-1 p-1 bg-slate-200/75 dark:bg-slate-800/90 rounded-xl" role="tablist">
          <button
            type="button"
            role="tab"
            aria-selected={mobileTab === 'map'}
            onClick={() => setMobileTab('map')}
            className={[
              'min-h-[40px] rounded-lg text-xs font-semibold transition-all active:scale-[0.98]',
              mobileTab === 'map'
                ? 'bg-white dark:bg-slate-900 text-slate-800 dark:text-slate-100 shadow-sm'
                : 'text-slate-500 dark:text-slate-400',
            ].join(' ')}
          >
            Map
          </button>
          <button
            type="button"
            role="tab"
            aria-selected={mobileTab === 'buses'}
            onClick={() => setMobileTab('buses')}
            className={[
              'min-h-[40px] rounded-lg text-xs font-semibold transition-all active:scale-[0.98]',
              mobileTab === 'buses'
                ? 'bg-white dark:bg-slate-900 text-slate-800 dark:text-slate-100 shadow-sm'
                : 'text-slate-500 dark:text-slate-400',
            ].join(' ')}
          >
            Buses ({buses.length})
          </button>
        </div>
      </div>

      {/* Main Grid: Map (Left) + Buses List (Right) */}
      <div className="grid grid-cols-1 lg:grid-cols-4 gap-5">
        {/* Map View */}
        <div
          className={[
            mobileTab === 'map' ? 'flex' : 'hidden',
            'lg:flex lg:col-span-3 min-w-0 bg-white dark:bg-slate-900 p-2.5 lg:p-4 rounded-2xl border border-slate-200 dark:border-slate-800 shadow-card flex-col justify-between transition-colors duration-200',
          ].join(' ')}
        >
          <div className="hidden lg:flex flex-wrap items-center justify-between gap-2 mb-3 px-1">
            <div className="flex items-center gap-2">
              <Navigation size={18} className="text-sky-500 shrink-0" />
              <h2 className="text-sm font-bold text-slate-800 dark:text-slate-100">Bus Location Map</h2>
            </div>
            {selectedBus && (
              <span className="text-xs text-slate-600 dark:text-slate-300 break-words">
                Viewing: <b className="text-sky-600 dark:text-sky-400">{selectedBus.bus_number}</b> ({selectedBus.driver_name})
              </span>
            )}
          </div>

          {isLoading ? (
            <div className="h-[calc(100dvh-15rem)] min-h-[300px] lg:h-[520px] flex items-center justify-center">
              <LoadingSpinner size="lg" />
            </div>
          ) : (
            <LiveMap
              center={mapCenter}
              hasExplicitCenter={hasExplicitCenter}
              focusKey={selectedBusId ?? 'all'}
              zoom={selectedBus ? 15 : 13}
              buses={buses}
              waypoints={selectedBus?.waypoints || []}
              heightClassName="h-[calc(100dvh-15rem)] min-h-[300px] lg:h-[520px]"
              onBusClick={(b) => setSelectedBusId(b.bus_id)}
            />
          )}

          {/* Mobile Docked Summary Card (<lg) */}
          <div className="lg:hidden mt-2.5 p-3 rounded-xl bg-slate-50 dark:bg-slate-800/80 border border-slate-200/80 dark:border-slate-700 flex items-center justify-between gap-2.5">
            <div className="min-w-0">
              {selectedBus ? (
                <>
                  <div className="flex items-center gap-2">
                    <span className="text-sm font-bold text-slate-800 dark:text-slate-100 truncate">{selectedBus.bus_number}</span>
                    <Badge variant={selectedBus.status === 'In Transit' || selectedBus.speed > 0 ? 'success' : 'neutral'} dot>
                      {selectedBus.status}
                    </Badge>
                  </div>
                  <p className="text-xs text-slate-500 dark:text-slate-400 truncate mt-0.5">
                    {selectedBus.driver_name} • {Math.round(selectedBus.speed)} km/h
                  </p>
                </>
              ) : (
                <>
                  <p className="text-xs font-bold text-slate-800 dark:text-slate-100">Showing All Buses ({buses.length})</p>
                  <p className="text-[11px] text-slate-500 dark:text-slate-400 truncate">Tap a marker or pick a bus to inspect route</p>
                </>
              )}
            </div>
            <div className="flex items-center gap-1.5 shrink-0">
              {selectedBus && (
                <button
                  type="button"
                  onClick={() => setSelectedBusId(null)}
                  className="min-h-[40px] px-2.5 rounded-lg text-xs font-semibold text-slate-600 dark:text-slate-200 bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-700 active:scale-[0.98]"
                >
                  All
                </button>
              )}
              <button
                type="button"
                onClick={() => setMobileTab('buses')}
                className="min-h-[40px] px-3 rounded-lg text-xs font-semibold bg-sky-500 text-white active:scale-[0.98]"
              >
                Switch Bus
              </button>
            </div>
          </div>

          <div className="hidden lg:flex pt-3 px-1 flex-wrap items-center justify-between gap-2 text-xs text-slate-500 dark:text-slate-400 border-t border-slate-100 dark:border-slate-800 mt-3">
            <span className="flex items-center gap-2">
              <span>🚌 Bus</span> • <span>🏫 School</span> • <span>📍 Stops</span>
            </span>
            <span>Click any bus card to focus on its route and stops.</span>
          </div>
        </div>

        {/* Bus List on the right */}
        <div
          className={[
            mobileTab === 'buses' ? 'block' : 'hidden',
            'lg:block space-y-3 min-w-0',
          ].join(' ')}
        >
          <div className="flex items-center justify-between px-1">
            <h3 className="text-xs font-bold text-slate-500 dark:text-slate-400 uppercase tracking-wider">
              All Buses ({buses.length})
            </h3>
            {selectedBus && (
              <button
                onClick={() => setSelectedBusId(null)}
                className="text-xs text-sky-600 dark:text-sky-400 hover:underline font-semibold py-1"
              >
                Show All
              </button>
            )}
          </div>

          <div className="space-y-2.5 lg:max-h-[560px] lg:overflow-y-auto lg:pr-1">
            {buses.length === 0 ? (
              <div className="bg-white dark:bg-slate-900 p-6 rounded-2xl border border-slate-200 dark:border-slate-800 text-center text-xs text-slate-400">
                No buses registered yet.
              </div>
            ) : (
              buses.map((b) => {
                const isSelected = selectedBus?.bus_id === b.bus_id
                const isInTransit = b.status === 'In Transit' || b.speed > 0

                return (
                  <div
                    key={b.bus_id}
                    onClick={() => {
                      setSelectedBusId(b.bus_id)
                      setMobileTab('map')
                    }}
                    className={[
                      'p-3.5 lg:p-4 rounded-xl lg:rounded-2xl border transition-all cursor-pointer text-left active:scale-[0.98]',
                      isSelected
                        ? 'bg-sky-50 border-sky-300 dark:bg-sky-500/15 dark:border-sky-500/40 shadow-sm'
                        : 'bg-white dark:bg-slate-900 border-slate-200 dark:border-slate-800 hover:border-slate-300 dark:hover:border-slate-700 hover:shadow-card',
                    ].join(' ')}
                  >
                    <div className="flex items-center justify-between mb-2">
                      <span className="font-bold text-sm text-slate-800 dark:text-slate-100 flex items-center gap-1.5">
                        <Bus size={15} className="text-sky-500" />
                        {b.bus_number}
                      </span>
                      <div className="flex items-center gap-1.5">
                        {b.is_stale && (
                          <span className="px-1.5 py-0.5 rounded text-[10px] font-bold bg-amber-100 text-amber-800 dark:bg-amber-500/20 dark:text-amber-300">
                            STALE
                          </span>
                        )}
                        <Badge variant={isInTransit ? 'success' : 'neutral'} dot>
                          {b.status}
                        </Badge>
                      </div>
                    </div>

                    <div className="space-y-1 text-xs text-slate-600 dark:text-slate-300">
                      <p className="flex items-center gap-1.5">
                        <User size={12} className="text-slate-400" />
                        <span>Driver: {b.driver_name}</span>
                      </p>
                      <p className="truncate">Route: {b.route_name}</p>
                      <div className="flex items-center justify-between pt-1">
                        <span className="text-slate-400">
                          {b.accuracy_metres != null ? `±${Math.round(b.accuracy_metres)}m (${b.gps_quality || 'GPS'})` : 'Speed:'}
                        </span>
                        <span className="font-semibold text-slate-700 dark:text-slate-200">{Math.round(b.speed)} km/h</span>
                      </div>
                    </div>
                  </div>
                )
              })
            )}
          </div>
        </div>
      </div>
    </div>
  )
}
