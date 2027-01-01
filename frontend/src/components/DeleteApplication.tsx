import { api } from '../lib/api'
import { useAction } from '../lib/useApi'
import { Button } from './ui/Button'
import { Dialog } from './ui/Dialog'
import { ErrorState } from './ui/States'

export function DeleteApplication({ id, name, onClose, onDeleted }: { id: string; name: string; onClose: () => void; onDeleted: () => void }) {
  const remove = useAction(async () => { await api(`/applications/${id}`, { method: 'DELETE' }); onDeleted() })
  return <Dialog title="Delete this application?" onClose={onClose}>
    <p className="max-w-prose text-sm">This deletes {name}'s application with its documents, results and history. It cannot be undone.</p>
    {remove.error && <div className="mt-4"><ErrorState>{remove.error}</ErrorState></div>}
    <div className="mt-6 flex flex-wrap justify-end gap-2"><Button variant="quiet" onClick={onClose}>Keep it</Button><Button variant="danger" busy={remove.busy} onClick={() => remove.run()}>Delete application</Button></div>
  </Dialog>
}
