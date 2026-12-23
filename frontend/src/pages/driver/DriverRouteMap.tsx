import { useState, useEffect, useRef } from 'react'
import { useQuery, useMutation } from '@tanstack/react-query'
import { MapPin, Users, Phone, Bus, Play, Square, Navigation, Radio, AlertTriangle, Activity } from 'lucide-react'
import { getDriverStudents, type StudentForDriver } from '../../api/attendance'
import {
  getBusTracking,
  updateBusLocation,
  sendTelemetryEvent,
  startTrip,
  stopTrip,
  type BusTrackingData
} from '../../api/tracking'
import { getErrorAwareRefetchInterval } from '../../api/polling'
import { LiveMap } from '../../components/ui/LiveMap'
import { Button } from '../../components/ui/Button'
import { Badge } from '../../components/ui/Badge'
import { LoadingSpinner } from '../../components/ui/LoadingSpinner'
import { useToast } from '../../components/ui/Toast'
import { useAuth } from '../../hooks/useAuth'

interface StopGroup {
  stopName: string
  students: StudentForDriver[]
}

export default function DriverRouteMap() {
  const { user } = useAuth()
  const { showToast } = useToast()
  // Validated driver bus allocation
  const busId = user?.bus_id || user?.user_id || 1

  const [isTripActive, setIsTripActive] = useState(false)
  const [activeTripId, setActiveTripId] = useState<number | null>(null)
  const [useSimulator, setUseSimulator] = useState(false)
  const [gpsError, setGpsError] = useState<string | null>(null)
  const [tripSummary, setTripSummary] = useState<{ distance_km: number; total_events: number } | null>(null)
  const [mobileTab, setMobileTab] = useState<'map' | 'stops'>('map')
  const [showMobileGpsNote, setShowMobileGpsNote] = useState(false)

  const simStepRef = useRef(0)
  const watchIdRef = useRef<number | null>(null)
  const sequenceNumberRef = useRef(1)
  const waypointsRef = useRef<BusTrackingData['waypoints']>([])
  const nextStopRef = useRef<string | null>(null)

  const isSimulatorAllowed = import.meta.env.VITE_ENABLE_SIMULATOR === 'true' || import.meta.env.DEV

  // 1. Fetch Route Students
  const { data: students = [], isLoading: loadingStudents } = useQuery({
    queryKey: ['driver-students'],
    queryFn: getDriverStudents,
  })

  // 2. Fetch Live Tracking State every 10 seconds (30s backoff on HTTP 429)
  const { data: tracking, refetch: refetchTracking } = useQuery({
    queryKey: ['driver-tracking', busId],
    queryFn: () => getBusTracking(busId),
    retry: false,
    refetchInterval: getErrorAwareRefetchInterval(10_000),
    refetchIntervalInBackground: false,
  })

  waypointsRef.current = tracking?.waypoints ?? []
  nextStopRef.current = tracking?.next_stop ?? null

  // Sync active trip state and monotonic sequence counter with backend state (safe across reloads)
  useEffect(() => {
    if (tracking) {
      if (tracking.status === 'In Transit' && tracking.trip_id) {
        const nextExpectedSeq = (tracking.last_trip_sequence ?? 0) + 1
        if (nextExpectedSeq > sequenceNumberRef.current) {
          sequenceNumberRef.current = nextExpectedSeq
        }
        setIsTripActive(true)
        setActiveTripId(tracking.trip_id)
      } else if (tracking.status === 'Idle' || tracking.status === 'Completed') {
        if (isTripActive && !activeTripId) {
          // Keep local active state until user stops or mutation finishes
        } else {
          setIsTripActive(false)
          setActiveTripId(null)
        }
      }
    }
  }, [tracking?.status, tracking?.trip_id, tracking?.last_trip_sequence])

  const startMut = useMutation({
    mutationFn: () => startTrip(busId),
    onSuccess: (data) => {
      setIsTripActive(true)
      setActiveTripId(data.trip_id)
      sequenceNumberRef.current = 1
      setGpsError(null)
      setTripSummary(null)
      showToast('Trip started! Live telemetry broadcasting is active.', 'success')
      refetchTracking()
    },
    onError: (err: any) => {
      const msg = err?.response?.data?.detail || 'Failed to start trip'
      showToast(msg, 'error')
    },
  })

  const stopMut = useMutation({
    mutationFn: () => stopTrip(busId),
    onSuccess: (data) => {
      setIsTripActive(false)
      setActiveTripId(null)
      if (data?.summary) {
        setTripSummary({
          distance_km: data.summary.distance_km || 0,
          total_events: data.summary.total_events || 0
        })
        showToast(
          `Trip ended successfully! Distance: ${data.summary.distance_km?.toFixed(2) || 0} km (${data.summary.total_events} events).`,
          'info'
        )
      } else {
        showToast('Trip ended. Broadcasting stopped.', 'info')
      }
      refetchTracking()
    },
    onError: (err: any) => {
      const msg = err?.response?.data?.detail || 'Failed to stop trip'
      showToast(msg, 'error')
    },
  })

  // Telemetry loop: device GPS watch or simulator
  useEffect(() => {
    if (!isTripActive) {
      if (watchIdRef.current !== null) {
        navigator.geolocation.clearWatch(watchIdRef.current)
        watchIdRef.current = null
      }
      return
    }

    if (useSimulator) {
      // Smoothly advance through route waypoints
      const interval = setInterval(() => {
        const waypoints = waypointsRef.current
        if (waypoints.length < 2) return
        simStepRef.current = (simStepRef.current + 1) % (waypoints.length * 10)
        const totalSegments = waypoints.length - 1
        const segmentProgress = (simStepRef.current / (waypoints.length * 10)) * totalSegments
        const currIndex = Math.min(Math.floor(segmentProgress), totalSegments - 1)
        const nextIndex = currIndex + 1
        const t = segmentProgress - currIndex

        const p1 = waypoints[currIndex]
        const p2 = waypoints[nextIndex]

        const currentLat = p1.lat + (p2.lat - p1.lat) * t
        const currentLng = p1.lng + (p2.lng - p1.lng) * t
        const speed = 28 + Math.sin(simStepRef.current) * 6
        const seq = sequenceNumberRef.current++

        if (activeTripId) {
          sendTelemetryEvent({
            client_event_id: crypto.randomUUID(),
            trip_id: activeTripId,
            bus_id: busId,
            trip_sequence_number: seq,
            latitude: currentLat,
            longitude: currentLng,
            speed_kmh: speed,
            heading_degrees: 45,
            accuracy_metres: 8.5,
            recorded_at: new Date().toISOString(),
            next_stop: p2.name,
          }).catch(() => {})
        } else {
          updateBusLocation({
            bus_id: busId,
            latitude: currentLat,
            longitude: currentLng,
            speed,
            heading: 45,
            status: 'In Transit',
            next_stop: p2.name,
            accuracy_metres: 8.5,
          }).catch(() => {})
        }
      }, 3000)

      return () => clearInterval(interval)
    } else {
      // Device GPS Geolocation (stays active without tearing down on 3s polling refetches)
      if ('geolocation' in navigator) {
        watchIdRef.current = navigator.geolocation.watchPosition(
          (pos) => {
            setGpsError(null)
            const speedKmh = pos.coords.speed ? pos.coords.speed * 3.6 : 0
            const seq = sequenceNumberRef.current++

            if (activeTripId) {
              sendTelemetryEvent({
                client_event_id: crypto.randomUUID(),
                trip_id: activeTripId,
                bus_id: busId,
                trip_sequence_number: seq,
                latitude: pos.coords.latitude,
                longitude: pos.coords.longitude,
                altitude_m: pos.coords.altitude || null,
                accuracy_metres: pos.coords.accuracy || null,
                speed_kmh: speedKmh,
                heading_degrees: pos.coords.heading || 0,
                recorded_at: new Date(pos.timestamp).toISOString(),
                next_stop: nextStopRef.current,
              }).catch((err) => {
                console.warn('Telemetry event transmission failed:', err)
              })
            } else {
              updateBusLocation({
                bus_id: busId,
                latitude: pos.coords.latitude,
                longitude: pos.coords.longitude,
                speed: speedKmh,
                heading: pos.coords.heading || 0,
                status: 'In Transit',
                accuracy_metres: pos.coords.accuracy || undefined,
              }).catch(() => {})
            }
          },
          (err) => {
            const errorMsg = `GPS signal error (${err.message}). Verify location permissions in your browser.`
            setGpsError(errorMsg)
            showToast(errorMsg, 'error')
          },
          { enableHighAccuracy: true, timeout: 8000, maximumAge: 0 }
        )
      } else {
        setGpsError('Geolocation API is not supported on this device/browser.')
      }
    }
  }, [isTripActive, useSimulator, busId, activeTripId])

  // Group students by pickup point
  const stopGroups: StopGroup[] = []
  const groupMap: Record<string, StudentForDriver[]> = {}

  for (const s of students) {
    const stop = s.pickup_point || 'General Campus Stop'
    if (!groupMap[stop]) groupMap[stop] = []
    groupMap[stop].push(s)
  }

  for (const [stopName, list] of Object.entries(groupMap)) {
    stopGroups.push({ stopName, students: list })
  }

  const mapBuses: BusTrackingData[] = tracking ? [tracking] : []
  const hasRealCoords = Boolean(tracking && tracking.has_coordinates && tracking.latitude != null && tracking.longitude != null)
  const fallbackStop = tracking?.waypoints?.[0]
  const currentCenter: [number, number] = hasRealCoords
    ? [tracking!.latitude!, tracking!.longitude!]
    : fallbackStop
    ? [fallbackStop.lat, fallbackStop.lng]
    : [28.6139, 77.209]

  return (
    <div className="space-y-3 lg:space-y-6 page-enter">
      {/* Desktop Header Banner (lg+) — unchanged */}
      <div className="hidden lg:flex lg:items-center lg:justify-between gap-4 bg-gradient-to-r from-slate-900 to-slate-800 p-6 rounded-2xl text-white shadow-sm">
        <div className="min-w-0">
          <div className="flex flex-wrap items-center gap-2 mb-1.5">
            <span className="text-xs uppercase tracking-wider text-amber-400 font-bold">
              Driver Operations
            </span>
            <span className="text-slate-500">•</span>
            <Badge
              variant={isTripActive ? 'success' : 'neutral'}
              dot
              className={isTripActive ? 'bg-emerald-500/20 text-emerald-300 ring-emerald-500/40' : 'bg-slate-700 text-slate-300'}
            >
              {isTripActive ? 'Live Telemetry Active' : 'Trip Idle'}
            </Badge>

            {tracking?.is_stale && isTripActive && (
              <Badge variant="warning" className="bg-amber-500/20 text-amber-300 ring-amber-500/40">
                Stale GPS (&gt;45s)
              </Badge>
            )}

            {tracking?.accuracy_metres != null && (
              <Badge variant="neutral" className="bg-sky-950/60 text-sky-300 border border-sky-700/50">
                ±{Math.round(tracking.accuracy_metres)}m ({tracking.gps_quality || 'GPS'})
              </Badge>
            )}
          </div>
          <h1 className="text-2xl font-bold tracking-tight">
            {tracking?.bus_number || 'Route Bus'} — Driver Console
          </h1>
          <p className="text-xs text-slate-300 mt-1">
            Route: <b className="text-white">{tracking?.route_name || 'Assigned Route'}</b> • Driver: {user?.name}
            {activeTripId ? ` • Trip #${activeTripId}` : ''}
          </p>
        </div>

        {/* Live Trip Controls */}
        <div className="flex flex-wrap items-center gap-3">
          {isSimulatorAllowed && (
            <label className="flex items-center gap-2 text-xs font-semibold bg-white/10 px-3 py-2 rounded-xl cursor-pointer hover:bg-white/15 transition-colors">
              <input
                type="checkbox"
                checked={useSimulator}
                onChange={(e) => setUseSimulator(e.target.checked)}
                className="rounded text-sky-500 focus:ring-0"
              />
              <Radio size={14} className={useSimulator ? 'text-sky-400' : 'text-slate-400'} />
              <span>Simulate Motion (Dev)</span>
            </label>
          )}

          {!isTripActive ? (
            <Button
              onClick={() => startMut.mutate()}
              isLoading={startMut.isPending}
              variant="success"
              leftIcon={<Play size={16} />}
              className="px-5 py-2.5 font-bold"
            >
              Start Trip
            </Button>
          ) : (
            <Button
              onClick={() => stopMut.mutate()}
              isLoading={stopMut.isPending}
              variant="danger"
              leftIcon={<Square size={16} />}
              className="px-5 py-2.5 font-bold"
            >
              End Trip
            </Button>
          )}
        </div>
      </div>

      {/* Desktop Foreground Tracking Limitation Notice */}
      <div className="hidden lg:flex p-3.5 bg-amber-50 border border-amber-200 rounded-xl items-start gap-3 text-amber-900 text-xs">
        <AlertTriangle className="text-amber-600 shrink-0 mt-0.5" size={16} />
        <p>
          <b>Foreground Web Tracking:</b> Browser-based GPS updates only while this screen and browser tab stay active and unlocked. Locking your phone or switching apps pauses updates until a dedicated background native app is used.
        </p>
      </div>

      {/* Mobile Compact Header + Segmented Switcher (<lg) */}
      <div className="lg:hidden space-y-2.5">
        <div className="flex items-center justify-between gap-2 bg-slate-900 text-white px-3.5 py-2.5 rounded-xl shadow-sm">
          <div className="min-w-0">
            <div className="flex items-center gap-2">
              <span className="font-bold text-sm truncate">{tracking?.bus_number || 'Route Bus'}</span>
              <Badge
                variant={isTripActive ? 'success' : 'neutral'}
                dot
                className={isTripActive ? 'bg-emerald-500/20 text-emerald-300 ring-emerald-500/40' : 'bg-slate-700 text-slate-300'}
              >
                {isTripActive ? 'Live' : 'Idle'}
              </Badge>
            </div>
            <p className="text-[11px] text-slate-300 truncate mt-0.5">
              {tracking?.route_name || 'Assigned Route'}
              {tracking?.accuracy_metres != null ? ` • ±${Math.round(tracking.accuracy_metres)}m (${tracking.gps_quality || 'GPS'})` : ''}
            </p>
          </div>

          <button
            type="button"
            onClick={() => setShowMobileGpsNote((v) => !v)}
            aria-expanded={showMobileGpsNote}
            className="shrink-0 min-h-[36px] px-2.5 py-1 rounded-lg bg-amber-500/15 border border-amber-400/30 text-amber-300 text-[11px] font-semibold flex items-center gap-1"
          >
            <AlertTriangle size={12} />
            <span>GPS Info</span>
          </button>
        </div>

        {showMobileGpsNote && (
          <div className="p-3 bg-amber-50 dark:bg-amber-500/10 border border-amber-200 dark:border-amber-500/30 rounded-xl flex items-start gap-2.5 text-amber-900 dark:text-amber-200 text-xs">
            <AlertTriangle className="text-amber-600 dark:text-amber-400 shrink-0 mt-0.5" size={14} />
            <p>
              <b>Foreground Web Tracking:</b> Browser-based GPS updates only while this screen and browser tab stay active and unlocked. Locking your phone or switching apps pauses updates until a dedicated background native app is used.
            </p>
          </div>
        )}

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
            Live Map
          </button>
          <button
            type="button"
            role="tab"
            aria-selected={mobileTab === 'stops'}
            onClick={() => setMobileTab('stops')}
            className={[
              'min-h-[40px] rounded-lg text-xs font-semibold transition-all active:scale-[0.98]',
              mobileTab === 'stops'
                ? 'bg-white dark:bg-slate-900 text-slate-800 dark:text-slate-100 shadow-sm'
                : 'text-slate-500 dark:text-slate-400',
            ].join(' ')}
          >
            Stops ({stopGroups.length})
          </button>
        </div>
      </div>

      {/* GPS Error Alert */}
      {gpsError && (
        <div className="p-4 bg-rose-50 dark:bg-rose-500/10 border border-rose-200 dark:border-rose-500/30 rounded-xl flex items-start gap-3 text-rose-800 dark:text-rose-200 text-sm">
          <AlertTriangle className="text-rose-600 dark:text-rose-400 shrink-0 mt-0.5" size={18} />
          <div className="flex-1">
            <p className="font-semibold">GPS Tracking Blocked</p>
            <p className="text-xs text-rose-700 dark:text-rose-300 mt-0.5">{gpsError}</p>
          </div>
        </div>
      )}

      {/* Trip Completed Summary */}
      {tripSummary && (
        <div className="p-4 bg-emerald-50 dark:bg-emerald-500/10 border border-emerald-200 dark:border-emerald-500/30 rounded-xl flex flex-wrap items-center justify-between gap-3 text-emerald-900 dark:text-emerald-200 text-sm">
          <div className="flex items-center gap-3 min-w-0">
            <Activity className="text-emerald-600 dark:text-emerald-400 shrink-0" size={20} />
            <div className="min-w-0">
              <p className="font-bold">Trip Completed</p>
              <p className="text-xs text-emerald-700 dark:text-emerald-300">
                Total Distance: <b>{tripSummary.distance_km.toFixed(2)} km</b> • Telemetry Records: <b>{tripSummary.total_events}</b>
              </p>
            </div>
          </div>
          <Button size="sm" variant="ghost" onClick={() => setTripSummary(null)}>
            Dismiss
          </Button>
        </div>
      )}

      {/* Live Map & Telemetry Dashboard */}
      <div className="grid grid-cols-1 lg:grid-cols-4 gap-4">
        {/* Map View */}
        <div
          className={[
            mobileTab === 'map' ? 'block' : 'hidden',
            'lg:block lg:col-span-3 min-w-0 bg-white dark:bg-slate-900 p-2.5 lg:p-4 rounded-2xl border border-slate-100 dark:border-slate-800 shadow-card transition-colors duration-200',
          ].join(' ')}
        >
          <div className="hidden lg:flex flex-wrap items-center justify-between gap-2 mb-3 px-1">
            <div className="flex items-center gap-2">
              <Navigation size={18} className="text-sky-500 shrink-0" />
              <h2 className="text-sm font-bold text-slate-800 dark:text-slate-100">Live GPS Map</h2>
            </div>
            {isTripActive && (
              <span className="text-xs font-semibold text-emerald-600 dark:text-emerald-400 flex items-center gap-1.5">
                <span className="h-2 w-2 rounded-full bg-emerald-500 pulse-dot" />
                Live Tracking Active
              </span>
            )}
          </div>
          <LiveMap
            center={currentCenter}
            hasExplicitCenter={hasRealCoords || Boolean(fallbackStop)}
            focusKey={busId}
            zoom={14}
            buses={mapBuses}
            waypoints={tracking?.waypoints || []}
            heightClassName="h-[calc(100dvh-20.5rem)] min-h-[260px] lg:h-[380px]"
          />

          {/* Mobile Docked Control Card (<lg) */}
          <div className="lg:hidden mt-2.5 p-3 rounded-xl bg-slate-900 text-white space-y-2.5">
            <div className="flex items-center justify-between gap-2 text-xs">
              <div className="min-w-0 flex-1">
                <span className="text-slate-400 text-[10px] uppercase tracking-wider block">Next Stop</span>
                <p className="font-bold text-white truncate">{tracking?.next_stop || 'Main Campus'}</p>
              </div>
              <div className="flex items-center gap-2 shrink-0">
                <span className="px-2 py-1 rounded-lg bg-white/10 font-bold">
                  {Math.round(tracking?.speed || 0)} km/h
                </span>
                {tracking?.is_stale && isTripActive && (
                  <span className="px-2 py-1 rounded-lg bg-amber-500/20 text-amber-300 font-semibold">
                    Stale
                  </span>
                )}
                {isSimulatorAllowed && (
                  <label className="flex items-center gap-1.5 px-2 py-1 rounded-lg bg-white/10 cursor-pointer">
                    <input
                      type="checkbox"
                      checked={useSimulator}
                      onChange={(e) => setUseSimulator(e.target.checked)}
                      className="h-3.5 w-3.5 rounded text-sky-500 focus:ring-0"
                    />
                    <span className="text-[11px] font-semibold">Sim</span>
                  </label>
                )}
              </div>
            </div>

            {!isTripActive ? (
              <Button
                onClick={() => startMut.mutate()}
                isLoading={startMut.isPending}
                variant="success"
                leftIcon={<Play size={16} />}
                className="w-full min-h-[48px] font-bold"
              >
                Start Trip
              </Button>
            ) : (
              <Button
                onClick={() => stopMut.mutate()}
                isLoading={stopMut.isPending}
                variant="danger"
                leftIcon={<Square size={16} />}
                className="w-full min-h-[48px] font-bold"
              >
                End Trip
              </Button>
            )}
          </div>
        </div>

        {/* Desktop Telemetry Stat Cards (lg+) */}
        <div className="hidden lg:block space-y-3 min-w-0">
          <div className="bg-white dark:bg-slate-900 p-4 rounded-2xl border border-slate-100 dark:border-slate-800 shadow-card">
            <span className="text-xs font-bold text-slate-400 uppercase tracking-wider">
              Speed & Next Stop
            </span>
            <div className="mt-2 flex items-baseline gap-2">
              <span className="text-3xl font-extrabold text-slate-800 dark:text-slate-100">
                {Math.round(tracking?.speed || 0)}
              </span>
              <span className="text-xs font-semibold text-slate-400">km/h</span>
            </div>
            <div className="mt-3 pt-3 border-t border-slate-100 dark:border-slate-800 text-xs text-slate-600 dark:text-slate-300 flex flex-wrap items-start justify-between gap-2">
              <span className="shrink-0">Next Designated Stop:</span>
              <b className="text-slate-800 dark:text-slate-100 text-right break-words min-w-0">
                {tracking?.next_stop || 'Main Campus'}
              </b>
            </div>
          </div>

          <div className="bg-white dark:bg-slate-900 p-4 rounded-2xl border border-slate-100 dark:border-slate-800 shadow-card">
            <span className="text-xs font-bold text-slate-400 uppercase tracking-wider">
              Total Students Assigned
            </span>
            <div className="mt-2 flex items-baseline gap-2">
              <span className="text-3xl font-extrabold text-sky-600 dark:text-sky-400">
                {students.length}
              </span>
              <span className="text-xs font-semibold text-slate-400">on this route</span>
            </div>
            <div className="mt-3 pt-3 border-t border-slate-100 dark:border-slate-800 text-xs text-slate-600 dark:text-slate-300 flex items-center justify-between gap-2">
              <span>Pickup Locations:</span>
              <b className="text-slate-800 dark:text-slate-100">{stopGroups.length} stops</b>
            </div>
          </div>
        </div>
      </div>

      {/* Stop by Stop Manifest (Desktop always visible; Mobile visible on Stops tab) */}
      <div
        className={[
          mobileTab === 'stops' ? 'block' : 'hidden',
          'lg:block bg-white dark:bg-slate-900 p-4 sm:p-6 rounded-2xl border border-slate-100 dark:border-slate-800 shadow-card space-y-4 transition-colors duration-200',
        ].join(' ')}
      >
        <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-2 border-b border-slate-100 dark:border-slate-800 pb-3">
          <div>
            <h2 className="text-base font-bold text-slate-800 dark:text-slate-100 flex items-center gap-2">
              <MapPin size={18} className="text-amber-500 shrink-0" />
              Route Pickup Manifest
            </h2>
            <p className="text-xs text-slate-500 dark:text-slate-400 mt-0.5">
              Pickup stops ordered by designated student locations.
            </p>
          </div>
          <span className="self-start sm:self-auto text-xs font-semibold bg-slate-100 dark:bg-slate-800 text-slate-600 dark:text-slate-300 px-3 py-1 rounded-lg whitespace-nowrap">
            {stopGroups.length} Stops Total
          </span>
        </div>

        {loadingStudents ? (
          <div className="py-8 flex justify-center">
            <LoadingSpinner size="md" />
          </div>
        ) : stopGroups.length === 0 ? (
          <div className="py-8 text-center text-sm text-slate-400">
            No students currently assigned to this bus route.
          </div>
        ) : (
          <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
            {stopGroups.map((group, idx) => (
              <div
                key={group.stopName}
                className="p-4 rounded-xl border border-slate-100 dark:border-slate-700/80 bg-slate-50/50 dark:bg-slate-800/50 hover:bg-slate-50 dark:hover:bg-slate-800 transition-colors space-y-3 min-w-0"
              >
                <div className="flex items-start justify-between gap-2">
                  <div className="flex items-center gap-2 min-w-0 flex-1">
                    <span className="h-6 w-6 rounded-full bg-sky-100 dark:bg-sky-500/20 text-sky-700 dark:text-sky-300 text-xs font-bold flex items-center justify-center shrink-0">
                      {idx + 1}
                    </span>
                    <h3 className="font-bold text-sm text-slate-800 dark:text-slate-100 break-words min-w-0">
                      {group.stopName}
                    </h3>
                  </div>
                  <span className="text-xs font-semibold text-slate-500 dark:text-slate-300 bg-white dark:bg-slate-900 px-2 py-0.5 rounded border border-slate-200 dark:border-slate-700 whitespace-nowrap shrink-0">
                    {group.students.length} {group.students.length === 1 ? 'student' : 'students'}
                  </span>
                </div>

                <div className="space-y-1.5 pt-1">
                  {group.students.map((student) => (
                    <div
                      key={student.student_id}
                      className="text-xs flex items-center justify-between gap-2 bg-white dark:bg-slate-900 px-2.5 py-2 rounded-lg border border-slate-100 dark:border-slate-700/80"
                    >
                      <div className="min-w-0">
                        <p className="font-semibold text-slate-700 dark:text-slate-200 truncate">{student.student_name}</p>
                        <p className="text-[10px] text-slate-400">Class {student.student_class}</p>
                      </div>
                      {student.phone && (
                        <a
                          href={`tel:${student.phone}`}
                          className="text-sky-600 dark:text-sky-400 hover:text-sky-700 min-h-[36px] min-w-[36px] sm:min-h-0 sm:min-w-0 p-1.5 flex items-center justify-center rounded-lg hover:bg-sky-50 dark:hover:bg-sky-500/15 shrink-0"
                          title={`Call ${student.parent_name || 'parent'}`}
                          aria-label={`Call ${student.parent_name || 'parent'}`}
                        >
                          <Phone size={14} />
                        </a>
                      )}
                    </div>
                  ))}
                </div>
              </div>
            ))}
          </div>
        )}
      </div>
    </div>
  )
}
