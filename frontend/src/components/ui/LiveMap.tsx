import { useEffect, useRef } from 'react'
import L from 'leaflet'
import 'leaflet/dist/leaflet.css'
import type { BusTrackingData, Waypoint } from '../../api/tracking'

interface LiveMapProps {
  center?: [number, number] | null
  hasExplicitCenter?: boolean
  focusKey?: string | number | null
  zoom?: number
  buses?: BusTrackingData[]
  waypoints?: Waypoint[]
  highlightStopName?: string
  height?: string
  heightClassName?: string
  onBusClick?: (bus: BusTrackingData) => void
}

function escapeHtml(value: unknown): string {
  return String(value ?? '')
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;')
    .replace(/'/g, '&#39;')
}

const GPS_QUALITY_STYLES: Record<string, string> = {
  good: 'background: #DCFCE7; color: #166534;',
  degraded: 'background: #FEF3C7; color: #92400E;',
  poor: 'background: #FEE2E2; color: #991B1B;',
  unknown: 'background: #F1F5F9; color: #475569;',
  no_fix: 'background: #F1F5F9; color: #475569;',
}

function createBusIcon(busNumber: string, isMoving: boolean) {
  const safeBusNumber = escapeHtml(busNumber)
  return L.divIcon({
    className: 'custom-bus-marker',
    html: `
      <div style="position: relative; display: flex; flex-direction: column; align-items: center; transform: translate(-50%, -50%); pointer-events: auto;">
        ${
          isMoving
            ? `<div style="position: absolute; width: 44px; height: 44px; background: rgba(56, 189, 248, 0.35); border-radius: 9999px; animation: ping 1.5s cubic-bezier(0, 0, 0.2, 1) infinite; top: -6px; left: -6px;"></div>`
            : ''
        }
        <div style="width: 32px; height: 32px; background: #0284C7; color: white; border-radius: 10px; display: flex; align-items: center; justify-content: center; box-shadow: 0 4px 10px rgba(0,0,0,0.3); border: 2px solid white; font-size: 16px;">
          🚌
        </div>
        <div style="margin-top: 2px; background: rgba(15, 23, 42, 0.85); backdrop-filter: blur(4px); color: white; padding: 2px 6px; border-radius: 6px; font-size: 10px; font-weight: 700; white-space: nowrap; border: 1px solid rgba(255,255,255,0.2); box-shadow: 0 2px 4px rgba(0,0,0,0.2);">
          ${safeBusNumber}
        </div>
      </div>
    `,
    iconSize: [32, 32],
    iconAnchor: [16, 16],
  })
}

function createStopIcon(name: string, isHighlighted: boolean) {
  const safeName = escapeHtml(name)
  return L.divIcon({
    className: 'custom-stop-marker',
    html: `
      <div style="position: relative; display: flex; flex-direction: column; align-items: center; transform: translate(-50%, -50%); pointer-events: auto;">
        <div style="width: ${isHighlighted ? '24px' : '18px'}; height: ${
      isHighlighted ? '24px' : '18px'
    }; background: ${isHighlighted ? '#10B981' : '#F59E0B'}; color: white; border-radius: 9999px; display: flex; align-items: center; justify-content: center; border: 2px solid white; box-shadow: 0 2px 6px rgba(0,0,0,0.2); font-size: 11px;">
          ${isHighlighted ? '⭐' : '📍'}
        </div>
        <div style="margin-top: 2px; background: white; color: ${
          isHighlighted ? '#065F46' : '#475569'
        }; padding: 1px 5px; border-radius: 4px; font-size: 9px; font-weight: 700; white-space: nowrap; border: 1px solid ${
      isHighlighted ? '#A7F3D0' : '#E2E8F0'
    }; box-shadow: 0 1px 3px rgba(0,0,0,0.1);">
          ${safeName}
        </div>
      </div>
    `,
    iconSize: [20, 20],
    iconAnchor: [10, 10],
  })
}

function createSchoolIcon(name: string) {
  const safeName = escapeHtml(name)
  return L.divIcon({
    className: 'custom-school-marker',
    html: `
      <div style="display: flex; flex-direction: column; align-items: center; transform: translate(-50%, -50%);">
        <div style="width: 30px; height: 30px; background: #4F46E5; color: white; border-radius: 9999px; display: flex; align-items: center; justify-content: center; border: 2px solid white; box-shadow: 0 4px 8px rgba(0,0,0,0.25); font-size: 15px;">
          🏫
        </div>
        <div style="margin-top: 2px; background: #1E1B4B; color: white; padding: 2px 6px; border-radius: 5px; font-size: 10px; font-weight: 700; white-space: nowrap;">
          ${safeName}
        </div>
      </div>
    `,
    iconSize: [30, 30],
    iconAnchor: [15, 15],
  })
}

export function LiveMap({
  center = [28.6139, 77.2090],
  hasExplicitCenter,
  focusKey,
  zoom = 13,
  buses = [],
  waypoints = [],
  highlightStopName,
  height = '420px',
  heightClassName,
  onBusClick,
}: LiveMapProps) {
  const mapContainerRef = useRef<HTMLDivElement>(null)
  const mapInstanceRef = useRef<L.Map | null>(null)
  const markersLayerRef = useRef<L.LayerGroup | null>(null)
  const routeLayerRef = useRef<L.Polyline | null>(null)
  const onBusClickRef = useRef(onBusClick)
  onBusClickRef.current = onBusClick

  const lastFocusKeyRef = useRef<string | number | null | undefined>(focusKey)
  const centeredForFocusRef = useRef(false)

  // Initialize Map once
  useEffect(() => {
    if (!mapContainerRef.current) return

    if (!mapInstanceRef.current) {
      const initialCenter: [number, number] = center ?? [28.6139, 77.2090]
      const map = L.map(mapContainerRef.current, {
        center: initialCenter,
        zoom,
        zoomControl: true,
      })

      L.tileLayer('https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png', {
        attribution: '&copy; OpenStreetMap contributors',
        maxZoom: 19,
      }).addTo(map)

      markersLayerRef.current = L.layerGroup().addTo(map)
      mapInstanceRef.current = map
      centeredForFocusRef.current = hasExplicitCenter !== false

      const container = mapContainerRef.current
      const resizeTimer = setTimeout(() => {
        map.invalidateSize()
      }, 200)

      let resizeObserver: ResizeObserver | null = null
      if (typeof ResizeObserver !== 'undefined') {
        resizeObserver = new ResizeObserver(() => {
          map.invalidateSize()
        })
        resizeObserver.observe(container)
      }

      return () => {
        clearTimeout(resizeTimer)
        if (resizeObserver) {
          resizeObserver.disconnect()
        }
        map.remove()
        mapInstanceRef.current = null
        centeredForFocusRef.current = false
      }
    }
  }, [])

  // Only reposition viewport on explicit focusKey changes or first valid center arrival
  useEffect(() => {
    const map = mapInstanceRef.current
    if (!map) return

    if (focusKey !== lastFocusKeyRef.current) {
      lastFocusKeyRef.current = focusKey
      centeredForFocusRef.current = false
    }

    if (!centeredForFocusRef.current && center) {
      const readyToCenter = hasExplicitCenter !== false
      if (readyToCenter) {
        map.setView(center, zoom, { animate: true })
        centeredForFocusRef.current = true
      }
    }
  }, [focusKey, center?.[0], center?.[1], zoom, hasExplicitCenter])

  // Update Layers (Buses, Waypoints, Polyline)
  useEffect(() => {
    const map = mapInstanceRef.current
    const markersLayer = markersLayerRef.current
    if (!map || !markersLayer) return

    markersLayer.clearLayers()

    // 1. Draw route polyline
    if (routeLayerRef.current) {
      map.removeLayer(routeLayerRef.current)
      routeLayerRef.current = null
    }

    if (waypoints.length > 1) {
      const latlngs: [number, number][] = waypoints.map((w) => [w.lat, w.lng])
      routeLayerRef.current = L.polyline(latlngs, {
        color: '#38BDF8',
        weight: 5,
        opacity: 0.8,
        dashArray: '8, 8',
      }).addTo(map)
    }

    // 2. Add Waypoint markers
    waypoints.forEach((w) => {
      let icon = createStopIcon(w.name, highlightStopName === w.name)
      if (w.type === 'school') {
        icon = createSchoolIcon(w.name)
      }
      const safeName = escapeHtml(w.name)
      const safeType = w.type === 'school' ? 'School Campus' : 'Pickup Stop'
      const marker = L.marker([w.lat, w.lng], { icon })
      marker.bindPopup(`
        <div style="font-family: sans-serif; font-size: 12px; padding: 2px;">
          <p style="font-weight: 700; color: var(--map-popup-title, #1E293B); margin: 0 0 4px 0;">${safeName}</p>
          <p style="color: var(--map-popup-muted, #64748B); margin: 0;">Type: <b>${safeType}</b></p>
        </div>
      `)
      markersLayer.addLayer(marker)
    })

    // 3. Add Bus markers (strictly skip buses with no real GPS coordinates)
    buses.forEach((b) => {
      if (!b.has_coordinates || b.latitude == null || b.longitude == null) {
        return
      }

      const isMoving = b.status === 'In Transit' && b.speed > 0
      const marker = L.marker([b.latitude, b.longitude], {
        icon: createBusIcon(b.bus_number, isMoving),
        zIndexOffset: 1000,
      })

      // Draw accuracy radius circle if available
      if (b.accuracy_metres && b.accuracy_metres > 0) {
        const accuracyCircle = L.circle([b.latitude, b.longitude], {
          radius: b.accuracy_metres,
          color: b.is_stale ? '#F59E0B' : '#0284C7',
          fillColor: b.is_stale ? '#F59E0B' : '#38BDF8',
          fillOpacity: 0.15,
          weight: 1,
        })
        markersLayer.addLayer(accuracyCircle)
      }

      const qualityKey = (b.gps_quality || 'unknown').toLowerCase()
      const qualityStyle = GPS_QUALITY_STYLES[qualityKey] || GPS_QUALITY_STYLES.unknown
      const safeQualityLabel = escapeHtml(qualityKey.toUpperCase())
      const qualityBadge = b.gps_quality
        ? `<span style="display: inline-block; padding: 1px 5px; border-radius: 4px; font-size: 9px; font-weight: 700; ${qualityStyle}">${safeQualityLabel}</span>`
        : ''

      const safeBusNumber = escapeHtml(b.bus_number)
      const safeDriverName = escapeHtml(b.driver_name)
      const safeRouteName = escapeHtml(b.route_name)
      const safeNextStop = escapeHtml(b.next_stop)
      const safeStatus = escapeHtml(b.status)
      const statusColor = b.status === 'In Transit' ? '#10B981' : '#64748B'

      marker.bindPopup(`
        <div style="font-family: sans-serif; font-size: 12px; min-width: 180px;">
          <div style="display: flex; align-items: center; justify-content: space-between; margin-bottom: 4px;">
            <div style="font-weight: 800; font-size: 13px; color: #38BDF8;">
              🚌 ${safeBusNumber}
            </div>
            ${b.is_stale ? '<span style="background: #FEF2F2; color: #991B1B; padding: 1px 5px; border-radius: 4px; font-size: 9px; font-weight: bold;">STALE</span>' : ''}
          </div>
          <div style="color: var(--map-popup-body, #334155); line-height: 1.4;">
            <p style="margin: 2px 0;">Driver: <b>${safeDriverName}</b></p>
            <p style="margin: 2px 0;">Route: <b>${safeRouteName}</b></p>
            <p style="margin: 2px 0;">Next Stop: <b>${safeNextStop}</b></p>
            <p style="margin: 2px 0;">Speed: <b>${Math.round(b.speed)} km/h</b></p>
            ${b.accuracy_metres ? `<p style="margin: 2px 0;">Accuracy: <b>±${Math.round(b.accuracy_metres)}m</b> ${qualityBadge}</p>` : ''}
            <p style="margin: 2px 0;">Status: <span style="color: ${statusColor}; font-weight: 700;">${safeStatus}</span></p>
          </div>
        </div>
      `)

      marker.on('click', () => {
        if (onBusClickRef.current) {
          onBusClickRef.current(b)
        }
      })

      markersLayer.addLayer(marker)
    })
  }, [buses, waypoints, highlightStopName])

  return (
    <div
      ref={mapContainerRef}
      style={heightClassName ? { width: '100%' } : { height, width: '100%' }}
      className={[
        'isolate relative z-0 w-full rounded-2xl overflow-hidden border border-slate-200 dark:border-slate-800 shadow-inner',
        heightClassName ?? '',
      ]
        .filter(Boolean)
        .join(' ')}
    />
  )
}
