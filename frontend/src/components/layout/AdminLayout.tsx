import { adminNavItems } from './Sidebar'
import { PortalLayout } from './PortalLayout'

export default function AdminLayout() {
  return <PortalLayout navItems={adminNavItems} role="admin" />
}
