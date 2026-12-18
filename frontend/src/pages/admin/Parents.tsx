import { useState, useCallback } from 'react'
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query'
import { Plus, Pencil, Trash2 } from 'lucide-react'
import {
  getParents,
  createParent,
  updateParent,
  deleteParent,
  type Parent,
  type ParentPayload,
} from '../../api/parents'
import { Table, type Column } from '../../components/ui/Table'
import { Modal } from '../../components/ui/Modal'
import { Button } from '../../components/ui/Button'
import { Input } from '../../components/ui/Input'
import { SearchBar } from '../../components/ui/SearchBar'
import { LoadingSpinner } from '../../components/ui/LoadingSpinner'
import { useToast } from '../../components/ui/Toast'

type FormErrors = Partial<Record<keyof ParentPayload | 'root', string>>

const emptyForm: ParentPayload = {
  name: '',
  phone: '',
  address: '',
  pickup_point: '',
  username: '',
  password: '',
}

export default function Parents() {
  const qc = useQueryClient()
  const { showToast } = useToast()

  const [search, setSearch] = useState('')
  const [isModalOpen, setIsModalOpen] = useState(false)
  const [editing, setEditing] = useState<Parent | null>(null)
  const [form, setForm] = useState<ParentPayload>(emptyForm)
  const [formErrors, setFormErrors] = useState<FormErrors>({})
  const [deleteTarget, setDeleteTarget] = useState<Parent | null>(null)

  const { data: parents = [], isLoading } = useQuery<Parent[]>({
    queryKey: ['parents'],
    queryFn: () => getParents(),
  })

  const createMut = useMutation({
    mutationFn: createParent,
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['parents'] })
      showToast('Parent registered successfully', 'success')
      closeModal()
    },
    onError: () => showToast('Failed to register parent', 'error'),
  })

  const updateMut = useMutation({
    mutationFn: ({ id, payload }: { id: number; payload: Partial<ParentPayload> }) =>
      updateParent(id, payload),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['parents'] })
      showToast('Parent updated successfully', 'success')
      closeModal()
    },
    onError: () => showToast('Failed to update parent', 'error'),
  })

  const deleteMut = useMutation({
    mutationFn: deleteParent,
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['parents'] })
      showToast('Parent removed', 'success')
      setDeleteTarget(null)
    },
    onError: () => showToast('Failed to delete parent', 'error'),
  })

  const openCreate = () => {
    setEditing(null)
    setForm(emptyForm)
    setFormErrors({})
    setIsModalOpen(true)
  }

  const openEdit = (p: Parent) => {
    setEditing(p)
    setForm({
      name: p.name || p.parent_name,
      phone: p.phone,
      address: p.address,
      pickup_point: p.pickup_point,
      username: p.username,
      password: '',
    })
    setFormErrors({})
    setIsModalOpen(true)
  }

  const closeModal = () => {
    setIsModalOpen(false)
    setEditing(null)
    setFormErrors({})
  }

  const validate = (): boolean => {
    const e: FormErrors = {}
    if (!form.name?.trim()) e.name = 'Name is required'
    if (!form.phone?.trim()) e.phone = 'Phone number is required'
    if (!form.address?.trim()) e.address = 'Address is required'
    if (!form.pickup_point?.trim()) e.pickup_point = 'Pickup point is required'
    if (!form.username?.trim()) e.username = 'Username is required'
    if (!editing && !form.password?.trim()) e.password = 'Password is required'
    setFormErrors(e)
    return Object.keys(e).length === 0
  }

  const handleSubmit = () => {
    if (!validate()) return
    if (editing) {
      updateMut.mutate({ id: editing.id || editing.parent_id, payload: form })
    } else {
      createMut.mutate(form)
    }
  }

  const handleSearch = useCallback((v: string) => setSearch(v), [])

  const filtered = parents.filter(
    (p: Parent) =>
      (p.name || p.parent_name || '').toLowerCase().includes(search.toLowerCase()) ||
      (p.phone ?? '').includes(search) ||
      (p.pickup_point ?? '').toLowerCase().includes(search.toLowerCase()) ||
      (p.username ?? '').toLowerCase().includes(search.toLowerCase()),
  )

  const columns: Column<Parent>[] = [
    { key: 'id', header: 'ID', sortable: true, className: 'w-16' },
    {
      key: 'name',
      header: 'Parent Name',
      sortable: true,
      render: (r) => <span className="font-medium text-slate-800 dark:text-slate-100">{r.name || r.parent_name}</span>,
    },
    { key: 'phone', header: 'Phone', sortable: true, className: 'whitespace-nowrap' },
    { key: 'address', header: 'Address', className: 'min-w-[180px]' },
    {
      key: 'pickup_point',
      header: 'Pickup Point',
      className: 'whitespace-nowrap',
      render: (r) => (
        <span className="inline-flex items-center gap-1.5 font-medium text-sky-700 dark:text-sky-300 bg-sky-50 dark:bg-sky-950/60 px-2.5 py-0.5 rounded-full text-xs whitespace-nowrap">
          📍 {r.pickup_point}
        </span>
      ),
    },
    { key: 'username', header: 'Username', className: 'text-slate-400 dark:text-slate-500 font-mono text-xs whitespace-nowrap' },
    {
      key: 'actions',
      header: '',
      className: 'w-24 text-right whitespace-nowrap',
      render: (r) => (
        <div className="flex items-center justify-end gap-1 whitespace-nowrap">
          <button
            type="button"
            onClick={() => openEdit(r)}
            className="min-h-[40px] min-w-[40px] sm:min-h-0 sm:min-w-0 p-2 sm:p-1.5 flex items-center justify-center text-slate-400 dark:text-slate-500 hover:text-slate-600 dark:hover:text-slate-200 rounded-lg hover:bg-slate-100 dark:hover:bg-slate-800 transition-colors"
            title="Edit"
            aria-label="Edit parent"
          >
            <Pencil size={15} />
          </button>
          <button
            type="button"
            onClick={() => setDeleteTarget(r)}
            className="min-h-[40px] min-w-[40px] sm:min-h-0 sm:min-w-0 p-2 sm:p-1.5 flex items-center justify-center text-slate-400 dark:text-slate-500 hover:text-red-500 dark:hover:text-red-400 rounded-lg hover:bg-red-50 dark:hover:bg-red-950/50 transition-colors"
            title="Delete"
            aria-label="Delete parent"
          >
            <Trash2 size={15} />
          </button>
        </div>
      ),
    },
  ]

  return (
    <div className="space-y-4 md:space-y-6">
      {/* Desktop Header (md+) — unchanged */}
      <div className="hidden md:flex sm:items-center sm:justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold text-slate-800 dark:text-slate-100">Parents</h1>
          <p className="text-sm text-slate-500 dark:text-slate-400 mt-0.5">Manage parent accounts, contact details, and pickup points</p>
        </div>
        <Button onClick={openCreate} className="w-auto flex items-center gap-2">
          <Plus size={16} /> Register Parent
        </Button>
      </div>

      {/* Desktop Search (md+) */}
      <div className="hidden md:block w-72">
        <SearchBar placeholder="Search parents…" onSearch={handleSearch} />
      </div>

      {/* Mobile Compact Search + Action Strip (<md) */}
      <div className="md:hidden flex items-center gap-2">
        <SearchBar placeholder="Search parents…" onSearch={handleSearch} className="flex-1 min-w-0" />
        <Button onClick={openCreate} size="sm" className="min-h-[44px] px-3.5 shrink-0 flex items-center gap-1.5">
          <Plus size={16} /> Add
        </Button>
      </div>

      {/* Mobile Card List (<md) */}
      <div className="md:hidden space-y-2.5">
        {isLoading ? (
          <div className="py-12 flex justify-center">
            <LoadingSpinner size="md" />
          </div>
        ) : filtered.length === 0 ? (
          <div className="bg-white dark:bg-slate-900 rounded-xl border border-slate-200 dark:border-slate-800 p-8 text-center text-sm text-slate-400 dark:text-slate-500">
            No parents found.
          </div>
        ) : (
          filtered.map((p) => {
            const pid = p.id || p.parent_id
            return (
              <div
                key={pid}
                className="rounded-xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-3.5 shadow-sm space-y-2.5 active:scale-[0.99] transition-transform"
              >
                <div className="flex items-start justify-between gap-2">
                  <div className="min-w-0">
                    <h3 className="font-bold text-sm text-slate-800 dark:text-slate-100 truncate">{p.name || p.parent_name}</h3>
                    <p className="text-xs text-slate-400 dark:text-slate-500 font-mono truncate">@{p.username}</p>
                  </div>
                  <span className="inline-flex items-center gap-1 font-medium text-sky-700 dark:text-sky-300 bg-sky-50 dark:bg-sky-950/60 px-2.5 py-0.5 rounded-full text-[11px] whitespace-nowrap shrink-0">
                    📍 {p.pickup_point}
                  </span>
                </div>

                <p className="text-xs text-slate-500 dark:text-slate-400 line-clamp-2">{p.address}</p>

                <div className="flex items-center justify-between gap-2 pt-1.5 border-t border-slate-100 dark:border-slate-800">
                  <a
                    href={`tel:${p.phone}`}
                    className="min-h-[40px] inline-flex items-center gap-1.5 text-xs font-semibold text-sky-600 dark:text-sky-400"
                  >
                    📞 {p.phone}
                  </a>
                  <div className="flex items-center gap-1.5">
                    <Button
                      size="sm"
                      variant="secondary"
                      onClick={() => openEdit(p)}
                      className="min-h-[40px] px-2.5"
                      aria-label="Edit parent"
                    >
                      <Pencil size={14} />
                    </Button>
                    <Button
                      size="sm"
                      variant="ghost"
                      onClick={() => setDeleteTarget(p)}
                      className="min-h-[40px] px-2.5 text-red-500 dark:text-red-400 hover:bg-red-50 dark:hover:bg-red-950/50"
                      aria-label="Delete parent"
                    >
                      <Trash2 size={14} />
                    </Button>
                  </div>
                </div>
              </div>
            )
          })
        )}
      </div>

      {/* Desktop Table (md+) — unchanged */}
      <div className="hidden md:block">
        <Table<Parent>
          columns={columns}
          data={filtered}
          isLoading={isLoading}
          keyExtractor={(r) => r.id || r.parent_id}
          emptyMessage="No parents found."
        />
      </div>

      {/* Register / Edit Modal */}
      <Modal
        isOpen={isModalOpen}
        onClose={closeModal}
        title={editing ? 'Edit Parent' : 'Register Parent Account'}
        description={editing ? 'Update parent contact and login details.' : 'Fill in the information to create a parent account.'}
      >
        <div className="space-y-4">
          <Input
            label="Full Name"
            placeholder="e.g. Priya Sharma"
            value={form.name || ''}
            onChange={(e) => setForm((f) => ({ ...f, name: e.target.value }))}
            error={formErrors.name}
            required
          />

          <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
            <Input
              label="Phone Number"
              placeholder="e.g. 9876543210"
              value={form.phone || ''}
              onChange={(e) => setForm((f) => ({ ...f, phone: e.target.value }))}
              error={formErrors.phone}
              required
            />
            <Input
              label="Designated Pickup Point"
              placeholder="e.g. Sector 10 Market"
              value={form.pickup_point || ''}
              onChange={(e) => setForm((f) => ({ ...f, pickup_point: e.target.value }))}
              error={formErrors.pickup_point}
              required
            />
          </div>

          <Input
            label="Residential Address"
            placeholder="e.g. 42, Vasant Kunj, New Delhi"
            value={form.address || ''}
            onChange={(e) => setForm((f) => ({ ...f, address: e.target.value }))}
            error={formErrors.address}
            required
          />

          <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 border-t border-slate-100 dark:border-slate-800 pt-3">
            <Input
              label="Username"
              placeholder="e.g. parent12"
              value={form.username || ''}
              onChange={(e) => setForm((f) => ({ ...f, username: e.target.value }))}
              error={formErrors.username}
              required
            />
            <Input
              label={editing ? 'Password (leave blank to keep)' : 'Password'}
              type="password"
              placeholder="••••••••"
              value={form.password || ''}
              onChange={(e) => setForm((f) => ({ ...f, password: e.target.value }))}
              error={formErrors.password}
              required={!editing}
            />
          </div>

          <div className="flex flex-col-reverse sm:flex-row sm:justify-end gap-2 pt-2">
            <Button variant="secondary" onClick={closeModal} className="w-full sm:w-auto">
              Cancel
            </Button>
            <Button
              onClick={handleSubmit}
              loading={createMut.isPending || updateMut.isPending}
              className="w-full sm:w-auto"
            >
              {editing ? 'Save Changes' : 'Register Parent'}
            </Button>
          </div>
        </div>
      </Modal>

      {/* Delete Confirmation Modal */}
      <Modal
        isOpen={deleteTarget !== null}
        onClose={() => setDeleteTarget(null)}
        title="Delete Parent"
        description="Are you sure you want to remove this parent? All linked students will also be deleted."
      >
        <div className="space-y-4">
          <p className="text-sm text-slate-600 dark:text-slate-300">
            You are about to delete{' '}
            <span className="font-semibold text-slate-800 dark:text-slate-100">
              {deleteTarget?.name || deleteTarget?.parent_name}
            </span>
            .
          </p>
          <div className="flex flex-col-reverse sm:flex-row sm:justify-end gap-2">
            <Button variant="secondary" onClick={() => setDeleteTarget(null)} className="w-full sm:w-auto">
              Cancel
            </Button>
            <Button
              variant="danger"
              loading={deleteMut.isPending}
              onClick={() => deleteTarget && deleteMut.mutate(deleteTarget.id || deleteTarget.parent_id)}
              className="w-full sm:w-auto"
            >
              Delete
            </Button>
          </div>
        </div>
      </Modal>
    </div>
  )
}
