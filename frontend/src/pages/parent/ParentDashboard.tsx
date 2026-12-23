import { useState } from 'react'
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query'
import { Bus, MapPin, Phone, User, CreditCard, Send, Navigation, Radio } from 'lucide-react'
import { getMyChildren, type Child } from '../../api/parents'
import { createRequest } from '../../api/requests'
import { getBusTracking, type BusTrackingData } from '../../api/tracking'
import { getErrorAwareRefetchInterval } from '../../api/polling'
import { Button } from '../../components/ui/Button'
import { Modal } from '../../components/ui/Modal'
import { Input } from '../../components/ui/Input'
import { Badge } from '../../components/ui/Badge'
import { LiveMap } from '../../components/ui/LiveMap'
import { LoadingSpinner } from '../../components/ui/LoadingSpinner'
import { useToast } from '../../components/ui/Toast'
import { useAuth } from '../../hooks/useAuth'

export default function ParentDashboard() {
  const { user } = useAuth()
  const qc = useQueryClient()
  const { showToast } = useToast()

  // Change Request Modal
  const [isModalOpen, setIsModalOpen] = useState(false)
  const [selectedStudentId, setSelectedStudentId] = useState<number>(0)
  const [newPickupPoint, setNewPickupPoint] = useState('')
  const [error, setError] = useState('')

  // Live Tracking Modal State
  const [trackingChild, setTrackingChild] = useState<Child | null>(null)
  const [selectedChildId, setSelectedChildId] = useState<number | null>(null)

  const { data: children = [], isLoading } = useQuery({
    queryKey: ['my-children'],
    queryFn: getMyChildren,
  })

  // Live Bus Tracking Query (polled every 6s when modal is open; 30s backoff on HTTP 429)
  const activeBusId = trackingChild?.bus_id ?? null
  const { data: liveTracking } = useQuery<BusTrackingData>({
    queryKey: ['live-bus-tracking', activeBusId],
    queryFn: () => getBusTracking(activeBusId!),
    enabled: trackingChild !== null && activeBusId !== null,
    retry: false,
    refetchInterval: getErrorAwareRefetchInterval(6_000),
    refetchIntervalInBackground: false,
  })

  const requestMut = useMutation({
    mutationFn: createRequest,
    onSuccess: () => {
      showToast('Transport change request submitted successfully!', 'success')
      closeModal()
    },
    onError: () => {
      showToast('Failed to submit transport request', 'error')
    },
  })

  const openModal = (studentId?: number) => {
    if (studentId) {
      setSelectedStudentId(studentId)
    } else if (children.length > 0) {
      setSelectedStudentId(children[0].id || children[0].student_id)
    }
    setNewPickupPoint('')
    setError('')
    setIsModalOpen(true)
  }

  const closeModal = () => {
    setIsModalOpen(false)
    setNewPickupPoint('')
    setError('')
  }

  const handleSubmit = (e: React.FormEvent) => {
    e.preventDefault()
    if (!newPickupPoint.trim()) {
      setError('Please specify the new pickup point')
      return
    }
    requestMut.mutate({
      student_id: selectedStudentId,
      requested_pickup_point: newPickupPoint,
    })
  }

  const totalBalance = children.reduce((sum, c) => sum + (c.fee_balance || 0), 0)
  const activeMobileChild =
    children.find((c) => (c.id || c.student_id) === selectedChildId) ?? children[0] ?? null

  return (
    <div className="space-y-4 md:space-y-6 page-enter">
      {/* Desktop Welcome Banner (md+) — unchanged */}
      <div className="hidden md:flex sm:items-center sm:justify-between gap-4 bg-gradient-to-r from-slate-900 to-slate-800 p-6 rounded-2xl text-white shadow-sm">
        <div className="min-w-0">
          <span className="text-xs uppercase tracking-wider text-sky-400 font-bold">
            Parent Portal
          </span>
          <h1 className="text-2xl font-bold mt-1 break-words">Welcome, {user?.name || 'Parent'}</h1>
          <p className="text-sm text-slate-300 mt-1">
            Track your children's real-time school transport, designated pickup stops, and fee status.
          </p>
        </div>
        <Button
          onClick={() => openModal()}
          className="bg-sky-500 hover:bg-sky-400 text-white flex items-center gap-2 w-auto self-auto"
        >
          <Send size={16} />
          Request Pickup Change
        </Button>
      </div>

      {/* Desktop Summary KPI Cards (md+) */}
      <div className="hidden md:grid grid-cols-3 gap-4">
        <div className="bg-white dark:bg-slate-900 p-5 rounded-2xl border border-slate-100 dark:border-slate-800 shadow-card">
          <span className="text-xs font-semibold text-slate-400 uppercase tracking-wider">Enrolled Children</span>
          <p className="text-3xl font-bold text-slate-800 dark:text-slate-100 mt-1">{children.length}</p>
          <span className="text-xs text-slate-400 mt-1 block">Active student profiles</span>
        </div>
        <div className="bg-white dark:bg-slate-900 p-5 rounded-2xl border border-slate-100 dark:border-slate-800 shadow-card">
          <span className="text-xs font-semibold text-slate-400 uppercase tracking-wider">Active Buses</span>
          <p className="text-3xl font-bold text-slate-800 dark:text-slate-100 mt-1">
            {new Set(children.map((c) => c.bus_number).filter(Boolean)).size}
          </p>
          <span className="text-xs text-slate-400 mt-1 block">Assigned transport fleet</span>
        </div>
        <div className="bg-white dark:bg-slate-900 p-5 rounded-2xl border border-slate-100 dark:border-slate-800 shadow-card">
          <span className="text-xs font-semibold text-slate-400 uppercase tracking-wider">Fee Status</span>
          <p
            className={`text-3xl font-bold mt-1 ${
              totalBalance > 0 ? 'text-rose-600 dark:text-rose-400' : 'text-emerald-600 dark:text-emerald-400'
            }`}
          >
            {totalBalance > 0 ? `₹${totalBalance.toLocaleString()}` : 'Cleared'}
          </p>
          <span className="text-xs text-slate-400 mt-1 block">
            {totalBalance > 0 ? 'Total outstanding balance' : 'All accounts fully paid'}
          </span>
        </div>
      </div>

      {/* Mobile Native App Experience (<md) */}
      <div className="md:hidden space-y-3.5">
        <div className="bg-gradient-to-r from-slate-900 to-slate-800 dark:from-slate-900 dark:to-slate-800 border border-transparent dark:border-slate-800 px-4 py-3.5 rounded-2xl text-white flex items-center justify-between gap-2">
          <div className="min-w-0">
            <p className="text-[11px] uppercase tracking-wider text-sky-400 font-bold">Welcome</p>
            <h2 className="text-base font-bold truncate">{user?.name || 'Parent'}</h2>
          </div>
          <div className="text-right shrink-0">
            <p className="text-[10px] uppercase tracking-wider text-slate-400">Fee Status</p>
            <p className={`text-sm font-bold ${totalBalance > 0 ? 'text-rose-400' : 'text-emerald-400'}`}>
              {totalBalance > 0 ? `₹${totalBalance.toLocaleString()} Due` : 'Cleared'}
            </p>
          </div>
        </div>

        {isLoading ? (
          <div className="py-16 flex justify-center">
            <LoadingSpinner size="lg" />
          </div>
        ) : children.length === 0 ? (
          <div className="bg-white dark:bg-slate-900 rounded-2xl border border-slate-200 dark:border-slate-800 p-8 text-center">
            <User size={32} className="text-slate-300 dark:text-slate-600 mx-auto mb-2" />
            <h3 className="text-sm font-semibold text-slate-700 dark:text-slate-200">No children linked</h3>
            <p className="text-xs text-slate-500 dark:text-slate-400 mt-1">
              Contact the school transport administrator to link your children.
            </p>
          </div>
        ) : (
          <>
            {children.length > 1 && (
              <div className="flex items-center gap-2 overflow-x-auto pb-1">
                {children.map((c) => {
                  const cid = c.id || c.student_id
                  const active = (activeMobileChild?.id || activeMobileChild?.student_id) === cid
                  return (
                    <button
                      key={cid}
                      type="button"
                      onClick={() => setSelectedChildId(cid)}
                      className={[
                        'min-h-[40px] px-3.5 py-2 rounded-full text-xs font-semibold whitespace-nowrap shrink-0 transition-all active:scale-[0.98]',
                        active
                          ? 'bg-sky-500 text-white shadow-sm'
                          : 'bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 text-slate-600 dark:text-slate-300',
                      ].join(' ')}
                    >
                      {c.name || c.student_name}
                    </button>
                  )
                })}
              </div>
            )}

            {activeMobileChild && (() => {
              const c = activeMobileChild
              const childId = c.id || c.student_id
              const childName = c.name || c.student_name
              const childClass = c.class_name || c.student_class
              const hasBalance = (c.fee_balance || 0) > 0

              return (
                <div className="bg-white dark:bg-slate-900 rounded-2xl border border-slate-200/80 dark:border-slate-800 p-4 shadow-sm space-y-3.5 transition-colors duration-200">
                  <div className="flex items-center justify-between gap-2 pb-3 border-b border-slate-100 dark:border-slate-800">
                    <div className="flex items-center gap-3 min-w-0">
                      <div className="w-11 h-11 rounded-2xl bg-gradient-to-br from-sky-400 to-sky-600 text-white flex items-center justify-center font-bold text-sm shrink-0">
                        {childName.slice(0, 2).toUpperCase()}
                      </div>
                      <div className="min-w-0">
                        <h3 className="text-base font-bold text-slate-800 dark:text-slate-100 truncate">{childName}</h3>
                        <p className="text-xs text-slate-400">Class {childClass}</p>
                      </div>
                    </div>
                    {hasBalance ? (
                      <Badge variant="danger" className="whitespace-nowrap shrink-0">Due: ₹{c.fee_balance}</Badge>
                    ) : (
                      <Badge variant="success" dot className="whitespace-nowrap shrink-0">Fees Cleared</Badge>
                    )}
                  </div>

                  <div className="grid grid-cols-2 gap-2.5 text-xs">
                    <div className="bg-slate-50 dark:bg-slate-800/70 rounded-xl p-2.5 border border-slate-100 dark:border-slate-700/80">
                      <span className="text-[10px] font-bold uppercase text-slate-400 block">Bus</span>
                      <span className="font-semibold text-slate-800 dark:text-slate-100 mt-0.5 block truncate">
                        {c.bus_number || 'Pending'}
                      </span>
                    </div>
                    <div className="bg-slate-50 dark:bg-slate-800/70 rounded-xl p-2.5 border border-slate-100 dark:border-slate-700/80">
                      <span className="text-[10px] font-bold uppercase text-slate-400 block">Route</span>
                      <span className="font-semibold text-slate-800 dark:text-slate-100 mt-0.5 block truncate">
                        {c.route_name || 'Unassigned'}
                      </span>
                    </div>
                    <div className="bg-slate-50 dark:bg-slate-800/70 rounded-xl p-2.5 border border-slate-100 dark:border-slate-700/80 col-span-2 flex items-center justify-between gap-2">
                      <div className="min-w-0">
                        <span className="text-[10px] font-bold uppercase text-slate-400 block">Pickup Stop</span>
                        <span className="font-semibold text-slate-800 dark:text-slate-100 block truncate">
                          {c.pickup_point || 'Not assigned'}
                        </span>
                      </div>
                      {c.driver_phone && (
                        <a
                          href={`tel:${c.driver_phone}`}
                          className="min-h-[36px] px-2.5 rounded-lg bg-sky-50 dark:bg-sky-500/15 text-sky-700 dark:text-sky-300 font-semibold inline-flex items-center gap-1 shrink-0"
                        >
                          <Phone size={12} />
                          Call Driver
                        </a>
                      )}
                    </div>
                  </div>

                  <div className="space-y-2 pt-1">
                    <Button
                      variant="primary"
                      disabled={!c.bus_id}
                      onClick={() => c.bus_id && setTrackingChild(c)}
                      leftIcon={<Navigation size={16} className="text-white" />}
                      className="w-full min-h-[48px] bg-gradient-to-r from-sky-500 to-blue-600 text-white font-bold disabled:opacity-50"
                      title={!c.bus_id ? 'No bus assigned to this child route yet' : 'View live bus location'}
                    >
                      {c.bus_id ? 'Live Track Bus' : 'No Bus Assigned'}
                    </Button>
                    <Button
                      size="sm"
                      variant="outline"
                      onClick={() => openModal(childId)}
                      className="w-full min-h-[44px] text-xs flex items-center justify-center gap-1.5"
                    >
                      <MapPin size={13} />
                      Request Different Pickup Point
                    </Button>
                  </div>
                </div>
              )
            })()}
          </>
        )}
      </div>

      {/* Desktop Children Cards (md+) */}
      <div className="hidden md:block">
        <h2 className="text-lg font-bold text-slate-800 dark:text-slate-100 mb-4">Children Transport Details</h2>

        {isLoading ? (
          <div className="py-20 flex justify-center">
            <LoadingSpinner size="lg" />
          </div>
        ) : children.length === 0 ? (
          <div className="bg-white dark:bg-slate-900 rounded-2xl border border-slate-200 dark:border-slate-800 p-12 text-center">
            <User size={36} className="text-slate-300 dark:text-slate-600 mx-auto mb-3" />
            <h3 className="text-base font-semibold text-slate-700 dark:text-slate-200">No children linked</h3>
            <p className="text-sm text-slate-500 dark:text-slate-400 mt-1">
              Please contact the school transport administrator to link your children.
            </p>
          </div>
        ) : (
          <div className="grid grid-cols-1 gap-5">
            {children.map((c) => {
              const childId = c.id || c.student_id
              const childName = c.name || c.student_name
              const childClass = c.class_name || c.student_class
              const hasBalance = (c.fee_balance || 0) > 0

              return (
                <div
                  key={childId}
                  className="bg-white dark:bg-slate-900 rounded-2xl border border-slate-100 dark:border-slate-800 p-4 sm:p-6 shadow-card hover:shadow-card-hover transition-all"
                >
                  {/* Top Bar: Name, Class, Actions */}
                  <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between pb-4 border-b border-slate-100 dark:border-slate-800 gap-3">
                    <div className="flex items-center gap-3 min-w-0">
                      <div className="w-11 h-11 sm:w-12 sm:h-12 rounded-2xl bg-gradient-to-br from-sky-400 to-sky-600 text-white flex items-center justify-center font-bold text-base shadow-sm shrink-0">
                        {childName.slice(0, 2).toUpperCase()}
                      </div>
                      <div className="min-w-0">
                        <h3 className="text-lg font-bold text-slate-800 dark:text-slate-100 truncate">{childName}</h3>
                        <p className="text-xs text-slate-400 font-medium">Class {childClass}</p>
                      </div>
                    </div>
                    <div className="flex flex-wrap items-center gap-2">
                      <Button
                        size="sm"
                        variant="primary"
                        disabled={!c.bus_id}
                        onClick={() => c.bus_id && setTrackingChild(c)}
                        leftIcon={<Navigation size={14} className="text-white" />}
                        className="min-h-[44px] sm:min-h-0 bg-gradient-to-r from-sky-500 to-blue-600 text-white font-semibold disabled:opacity-50"
                        title={!c.bus_id ? 'No bus assigned to this child route yet' : 'View live bus location'}
                      >
                        {c.bus_id ? 'Live Track Bus' : 'No Bus Assigned'}
                      </Button>
                      {hasBalance ? (
                        <Badge variant="danger" className="whitespace-nowrap">Due: ₹{c.fee_balance}</Badge>
                      ) : (
                        <Badge variant="success" dot className="whitespace-nowrap">Fees Cleared</Badge>
                      )}
                    </div>
                  </div>

                  {/* Details Grid: Bus, Route, Pickup Point */}
                  <div className="grid grid-cols-1 md:grid-cols-2 gap-6 py-4">
                    {/* Bus & Driver Details */}
                    <div className="space-y-2.5">
                      <span className="text-xs font-bold text-slate-400 uppercase tracking-wider block">
                        Assigned Bus Service
                      </span>
                      <div className="flex items-center gap-2 text-sm text-slate-700 dark:text-slate-300">
                        <Bus size={16} className="text-sky-500" />
                        <span className="font-semibold text-slate-800 dark:text-slate-100">
                          {c.bus_number || 'Pending Allocation'}
                        </span>
                      </div>
                      <div className="flex items-center gap-2 text-sm text-slate-700 dark:text-slate-300">
                        <User size={16} className="text-slate-400" />
                        <span>Driver: <b className="text-slate-800 dark:text-slate-100">{c.driver_name || 'N/A'}</b></span>
                      </div>
                      <div className="flex items-center gap-2 text-sm text-slate-700 dark:text-slate-300">
                        <Phone size={16} className="text-slate-400" />
                        <span>Contact: {c.driver_phone ? (
                          <a href={`tel:${c.driver_phone}`} className="text-sky-600 dark:text-sky-400 hover:underline">{c.driver_phone}</a>
                        ) : 'N/A'}</span>
                      </div>
                    </div>

                    {/* Route & Pickup Stop */}
                    <div className="space-y-2.5">
                      <span className="text-xs font-bold text-slate-400 uppercase tracking-wider block">
                        Route & Pickup Location
                      </span>
                      <div className="flex items-center gap-2 text-sm text-slate-700 dark:text-slate-300">
                        <MapPin size={16} className="text-sky-500" />
                        <span>
                          Route: <strong className="text-slate-800 dark:text-slate-100">{c.route_name || 'Unassigned'}</strong>
                        </span>
                      </div>
                      <div className="flex items-start gap-2 text-sm text-slate-700 dark:text-slate-300">
                        <MapPin size={16} className="text-emerald-500 mt-0.5" />
                        <span>
                          Your Pickup Stop: <strong className="text-slate-800 dark:text-slate-100">{c.pickup_point || 'Not assigned'}</strong>
                        </span>
                      </div>
                      <div className="flex items-center gap-2 text-sm text-slate-700 dark:text-slate-300">
                        <CreditCard size={16} className="text-slate-400" />
                        <span>Paid: ₹{c.fee_paid} • Balance: ₹{c.fee_balance}</span>
                      </div>
                    </div>
                  </div>

                  {/* Actions Footer */}
                  <div className="pt-3 border-t border-slate-100 dark:border-slate-800 flex flex-wrap items-center justify-between gap-3">
                    <p className="text-xs text-slate-400">
                      Want to modify this child's designated stop?
                    </p>
                    <Button
                      size="sm"
                      variant="outline"
                      onClick={() => openModal(childId)}
                      className="w-full sm:w-auto min-h-[44px] sm:min-h-0 text-xs flex items-center gap-1.5"
                    >
                      <MapPin size={13} />
                      Request Different Pickup Point
                    </Button>
                  </div>
                </div>
              )
            })}
          </div>
        )}
      </div>

      {/* Live Bus Tracking Modal */}
      <Modal
        isOpen={trackingChild !== null}
        onClose={() => setTrackingChild(null)}
        title={`Live Bus Tracking — ${trackingChild?.name || trackingChild?.student_name}`}
        description={`Bus ${trackingChild?.bus_number || 'Route Bus'} • ${trackingChild?.route_name || 'Assigned Route'}`}
        size="lg"
      >
        <div className="space-y-4">
          {/* Status strip */}
          <div className="flex flex-wrap items-center justify-between gap-2 p-3 bg-slate-50 dark:bg-slate-800/70 rounded-xl border border-slate-100 dark:border-slate-700 text-xs">
            <div className="flex items-center gap-2">
              <span className={`h-2 w-2 rounded-full ${liveTracking?.status === 'In Transit' ? 'bg-emerald-500 pulse-dot' : 'bg-slate-400'}`} />
              <span className="font-semibold text-slate-800 dark:text-slate-100">
                Status: {liveTracking?.status || 'Idle'}
              </span>
              <span className="text-slate-300 dark:text-slate-600">|</span>
              <span className="text-slate-600 dark:text-slate-300">
                Speed: <b>{Math.round(liveTracking?.speed || 0)} km/h</b>
              </span>
              {liveTracking?.accuracy_metres != null && (
                <>
                  <span className="text-slate-300 dark:text-slate-600">|</span>
                  <span className="text-slate-500 dark:text-slate-400">
                    Accuracy: <b>±{Math.round(liveTracking.accuracy_metres)}m</b>
                  </span>
                </>
              )}
            </div>
            <div className="text-slate-500 dark:text-slate-400">
              Your Stop: <b className="text-emerald-600 dark:text-emerald-400">{trackingChild?.pickup_point || 'Designated Stop'}</b>
            </div>
          </div>

          {/* Stale or Waiting Notice */}
          {liveTracking?.is_stale && (
            <div className="p-2.5 bg-amber-50 dark:bg-amber-500/10 border border-amber-200 dark:border-amber-500/30 rounded-lg text-xs text-amber-800 dark:text-amber-200 flex items-center gap-2">
              <span>⚠️</span>
              <span>Bus location is stale (last update was more than 45s ago). Vehicle may be in a low connectivity zone.</span>
            </div>
          )}

          {liveTracking && !liveTracking.has_coordinates && (
            <div className="p-2.5 bg-sky-50 dark:bg-sky-500/10 border border-sky-200 dark:border-sky-500/30 rounded-lg text-xs text-sky-800 dark:text-sky-200 flex items-center gap-2">
              <span>ℹ️</span>
              <span>Bus is currently idle. Waiting for driver to start trip and broadcast live coordinates.</span>
            </div>
          )}

          {/* Interactive Leaflet Map */}
          {(() => {
            const hasRealCoords = Boolean(
              liveTracking?.has_coordinates && liveTracking.latitude != null && liveTracking.longitude != null
            )
            const firstWaypoint = liveTracking?.waypoints?.[0]
            const mapCenter: [number, number] = hasRealCoords
              ? [liveTracking!.latitude!, liveTracking!.longitude!]
              : firstWaypoint
              ? [firstWaypoint.lat, firstWaypoint.lng]
              : [28.6139, 77.209]

            return (
              <LiveMap
                center={mapCenter}
                hasExplicitCenter={hasRealCoords || Boolean(firstWaypoint)}
                focusKey={activeBusId ?? 'none'}
                zoom={14}
                buses={liveTracking ? [liveTracking] : []}
                waypoints={liveTracking?.waypoints || []}
                highlightStopName={trackingChild?.pickup_point || undefined}
                heightClassName="h-[46dvh] min-h-[260px] sm:h-[340px]"
              />
            )
          })()}

          <div className="flex flex-wrap items-center justify-between gap-2 text-xs text-slate-400 pt-1">
            <span>Next stop: <b className="text-slate-700 dark:text-slate-200">{liveTracking?.next_stop || 'School Campus'}</b></span>
            <span>Driver: <b className="text-slate-700 dark:text-slate-200">{trackingChild?.driver_name}</b> ({trackingChild?.driver_phone})</span>
          </div>
        </div>
      </Modal>

      {/* Change Request Modal */}
      <Modal
        isOpen={isModalOpen}
        onClose={closeModal}
        title="Request Transport Pickup Change"
      >
        <form onSubmit={handleSubmit} className="space-y-4">
          <p className="text-sm text-slate-600 dark:text-slate-300">
            Submit a request to change your child's designated bus pickup or drop-off location.
          </p>

          <div className="space-y-1.5">
            <label className="block text-sm font-medium text-slate-700 dark:text-slate-300">Select Child *</label>
            <select
              className="w-full min-h-[44px] sm:min-h-0 px-3 py-2 border border-slate-300 dark:border-slate-700 rounded-lg text-base sm:text-sm bg-white dark:bg-slate-800 text-slate-800 dark:text-slate-100 focus:outline-none focus:ring-2 focus:ring-sky-500"
              value={selectedStudentId}
              onChange={(e) => setSelectedStudentId(parseInt(e.target.value))}
            >
              {children.map((c) => (
                <option key={c.id || c.student_id} value={c.id || c.student_id}>
                  {c.name || c.student_name} (Class {c.class_name || c.student_class})
                </option>
              ))}
            </select>
          </div>

          <Input
            label="Requested Pickup Stop *"
            placeholder="e.g. Near Purana Bazar Crossing, Block B"
            value={newPickupPoint}
            onChange={(e) => setNewPickupPoint(e.target.value)}
            error={error}
          />

          <div className="flex flex-col-reverse sm:flex-row sm:justify-end gap-2 sm:gap-3 pt-4 border-t border-slate-200 dark:border-slate-800">
            <Button type="button" variant="ghost" onClick={closeModal} className="w-full sm:w-auto">
              Cancel
            </Button>
            <Button type="submit" disabled={requestMut.isPending} className="w-full sm:w-auto">
              {requestMut.isPending ? 'Submitting...' : 'Submit Request'}
            </Button>
          </div>
        </form>
      </Modal>
    </div>
  )
}
