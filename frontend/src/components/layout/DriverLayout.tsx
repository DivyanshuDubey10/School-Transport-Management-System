import { driverNavItems } from './Sidebar'
import { PortalLayout } from './PortalLayout'

export default function DriverLayout() {
  return <PortalLayout navItems={driverNavItems} role="driver" />
}
