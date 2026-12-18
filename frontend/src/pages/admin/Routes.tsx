import { useState } from 'react'
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query'
import { Plus, Pencil, Trash2 } from 'lucide-react'
import {
  getRoutes,
  createRoute,
  updateRoute,
  deleteRoute,
  type Route,
  type RoutePayload,
} from '../../api/routes'
import { Table, type Column } from '../../components/ui/Table'
import { Modal } from '../../components/ui/Modal'
import { Button } from '../../components/ui/Button'
import { Input } from '../../components/ui/Input'
import { SearchBar } from '../../components/ui/SearchBar'
import { LoadingSpinner } from '../../components/ui/LoadingSpinner'
import { useToast } from '../../components/ui/Toast'

type FormErrors = Partial<Record<keyof RoutePayload | 'root', string>>

const emptyForm: RoutePayload = {
  route_name: '',
}

export default function Routes() {
  const qc = useQueryClient()
  const { showToast } = useToast()

  const [search, setSearch] = useState('')
  const [isModalOpen, setIsModalOpen] = useState(false)
  const [editing, setEditing] = useState<Route | null>(null)
  const [form, setForm] = useState<RoutePayload>(emptyForm)
  const [formErrors, setFormErrors] = useState<FormErrors>({})
  const [deleteTarget, setDeleteTarget] = useState<Route | null>(null)

  const { data: routes = [], isLoading } = useQuery({
    queryKey: ['routes', search],
    queryFn: () => getRoutes(search),
  })

  const createMut = useMutation({
    mutationFn: createRoute,
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['routes'] })
      showToast('Route created successfully', 'success')
      closeModal()
    },
    onError: () => showToast('Failed to create route', 'error'),
  })

  const updateMut = useMutation({
    mutationFn: ({ id, payload }: { id: number; payload: RoutePayload }) =>
      updateRoute(id, payload),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['routes'] })
      showToast('Route updated successfully', 'success')
      closeModal()
    },
    onError: () => showToast('Failed to update route', 'error'),
  })

  const deleteMut = useMutation({
    mutationFn: (id: number) => deleteRoute(id),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['routes'] })
      showToast('Route deleted successfully', 'success')
      setDeleteTarget(null)
    },
    onError: () => showToast('Failed to delete route', 'error'),
  })

  const openCreate = () => {
    setEditing(null)
    setForm(emptyForm)
    setFormErrors({})
    setIsModalOpen(true)
  }

  const openEdit = (route: Route) => {
    setEditing(route)
    setForm({
      route_name: route.route_name,
    })
    setFormErrors({})
    setIsModalOpen(true)
  }

  const closeModal = () => {
    setIsModalOpen(false)
    setEditing(null)
    setForm(emptyForm)
    setFormErrors({})
  }

  const validate = (): boolean => {
    const errs: FormErrors = {}
    if (!form.route_name.trim()) errs.route_name = 'Route name is required'
    setFormErrors(errs)
    return Object.keys(errs).length === 0
  }

  const handleSubmit = (e: React.FormEvent) => {
    e.preventDefault()
    if (!validate()) return

    if (editing) {
      updateMut.mutate({ id: editing.id || editing.route_id, payload: form })
    } else {
      createMut.mutate(form)
    }
  }

  const columns: Column<Route>[] = [
    {
      key: 'route_id',
      header: 'Route ID',
      className: 'whitespace-nowrap',
      render: (r) => <span className="font-mono text-xs text-slate-500 dark:text-slate-400">#{r.id || r.route_id}</span>,
    },
    {
      key: 'route_name',
      header: 'Route Name',
      render: (r) => <span className="font-semibold text-slate-800 dark:text-slate-100">{r.route_name}</span>,
    },
    {
      key: 'actions',
      header: 'Actions',
      className: 'whitespace-nowrap',
      render: (r) => (
        <div className="flex items-center gap-1.5 whitespace-nowrap">
          <Button
            size="sm"
            variant="ghost"
            onClick={() => openEdit(r)}
            aria-label="Edit route"
            className="text-slate-600 dark:text-slate-400 hover:text-sky-600 dark:hover:text-sky-400"
          >
            <Pencil size={15} />
          </Button>
          <Button
            size="sm"
            variant="ghost"
            onClick={() => setDeleteTarget(r)}
            aria-label="Delete route"
            className="text-slate-600 dark:text-slate-400 hover:text-rose-600 dark:hover:text-rose-400"
          >
            <Trash2 size={15} />
          </Button>
        </div>
      ),
    },
  ]

  return (
    <div className="space-y-4 md:space-y-6">
      {/* Desktop Header (md+) — unchanged */}
      <div className="hidden md:flex sm:items-center sm:justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold text-slate-800 dark:text-slate-100 tracking-tight">Designated Routes</h1>
          <p className="text-sm text-slate-500 dark:text-slate-400 mt-1">
            Manage school transport paths across city and suburban sectors.
          </p>
        </div>
        <Button onClick={openCreate} className="w-auto flex items-center gap-2">
          <Plus size={18} />
          Add New Route
        </Button>
      </div>

      {/* Desktop Search Bar (md+) */}
      <div className="hidden md:block max-w-sm">
        <SearchBar
          value={search}
          onChange={setSearch}
          placeholder="Search by route name..."
        />
      </div>

      {/* Mobile Compact Search + Action Strip (<md) */}
      <div className="md:hidden flex items-center gap-2">
        <SearchBar
          value={search}
          onChange={setSearch}
          placeholder="Search routes…"
          className="flex-1 min-w-0"
        />
        <Button onClick={openCreate} size="sm" className="min-h-[44px] px-3.5 shrink-0 flex items-center gap-1.5">
          <Plus size={16} /> Add
        </Button>
      </div>

      {/* Mobile Card List (<md) */}
      <div className="md:hidden space-y-2.5">
        {isLoading ? (
          <div className="py-12 flex justify-center">
            <LoadingSpinner size="lg" />
          </div>
        ) : routes.length === 0 ? (
          <div className="bg-white dark:bg-slate-900 rounded-xl border border-slate-200 dark:border-slate-800 p-8 text-center text-sm text-slate-400 dark:text-slate-500">
            No routes found.
          </div>
        ) : (
          routes.map((r) => (
            <div
              key={r.id || r.route_id}
              className="rounded-xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-3.5 shadow-sm flex items-center justify-between gap-3 active:scale-[0.99] transition-transform"
            >
              <div className="min-w-0">
                <span className="font-mono text-[11px] text-slate-400 dark:text-slate-500">#{r.id || r.route_id}</span>
                <h3 className="font-bold text-sm text-slate-800 dark:text-slate-100 truncate">{r.route_name}</h3>
              </div>
              <div className="flex items-center gap-1.5 shrink-0">
                <Button
                  size="sm"
                  variant="secondary"
                  onClick={() => openEdit(r)}
                  className="min-h-[40px] px-2.5"
                  aria-label="Edit route"
                >
                  <Pencil size={14} />
                </Button>
                <Button
                  size="sm"
                  variant="ghost"
                  onClick={() => setDeleteTarget(r)}
                  className="min-h-[40px] px-2.5 text-rose-600 dark:text-rose-400 hover:bg-rose-50 dark:hover:bg-rose-950/50"
                  aria-label="Delete route"
                >
                  <Trash2 size={14} />
                </Button>
              </div>
            </div>
          ))
        )}
      </div>

      {/* Desktop Table (md+) — unchanged */}
      <div className="hidden md:block">
        {isLoading ? (
          <div className="py-20 flex justify-center">
            <LoadingSpinner size="lg" />
          </div>
        ) : (
          <Table columns={columns} data={routes} keyField="route_id" />
        )}
      </div>

      {/* Add / Edit Modal */}
      <Modal
        isOpen={isModalOpen}
        onClose={closeModal}
        title={editing ? 'Edit Route' : 'Create New Route'}
      >
        <form onSubmit={handleSubmit} className="space-y-4">
          <Input
            label="Route Name *"
            placeholder="e.g. Vasant Kunj - Route A"
            value={form.route_name}
            onChange={(e) => setForm({ ...form, route_name: e.target.value })}
            error={formErrors.route_name}
          />
          <div className="flex flex-col-reverse sm:flex-row sm:justify-end gap-2 sm:gap-3 pt-4 border-t border-slate-200 dark:border-slate-800">
            <Button type="button" variant="ghost" onClick={closeModal} className="w-full sm:w-auto">
              Cancel
            </Button>
            <Button
              type="submit"
              disabled={createMut.isPending || updateMut.isPending}
              className="w-full sm:w-auto"
            >
              {editing ? 'Save Changes' : 'Create Route'}
            </Button>
          </div>
        </form>
      </Modal>

      {/* Delete Confirmation Modal */}
      <Modal
        isOpen={!!deleteTarget}
        onClose={() => setDeleteTarget(null)}
        title="Confirm Delete Route"
      >
        <p className="text-sm text-slate-600 dark:text-slate-300">
          Are you sure you want to delete route{' '}
          <strong className="text-slate-800 dark:text-slate-100">{deleteTarget?.route_name}</strong>?
          This will unassign all buses and students associated with this route.
        </p>
        <div className="flex flex-col-reverse sm:flex-row sm:justify-end gap-2 sm:gap-3 mt-6">
          <Button variant="ghost" onClick={() => setDeleteTarget(null)} className="w-full sm:w-auto">
            Cancel
          </Button>
          <Button
            variant="danger"
            disabled={deleteMut.isPending}
            onClick={() => deleteTarget && deleteMut.mutate(deleteTarget.id || deleteTarget.route_id)}
            className="w-full sm:w-auto"
          >
            {deleteMut.isPending ? 'Deleting...' : 'Delete Route'}
          </Button>
        </div>
      </Modal>
    </div>
  )
}

