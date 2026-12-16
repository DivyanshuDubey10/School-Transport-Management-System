import { parentNavItems } from './Sidebar'
import { PortalLayout } from './PortalLayout'

export default function ParentLayout() {
  return <PortalLayout navItems={parentNavItems} role="parent" />
}
