/** The part of Google Identity Services that is used here. https://developers.google.com/identity/gsi/web/reference/js-reference */
interface GoogleId {
  initialize(options: { client_id: string; nonce: string; callback: (answer: { credential: string }) => void }): void
  renderButton(parent: HTMLElement, options: Record<string, string | number>): void
}
declare global { interface Window { google?: { accounts: { id: GoogleId } } } }

let script: Promise<GoogleId> | null = null
/** Only the sign-in page asks for it, so no other page contacts Google. It must come from Google's own address. */
export function loadGoogle() {
  script ??= new Promise<GoogleId>((resolve, reject) => {
    const tag = document.createElement('script')
    tag.src = 'https://accounts.google.com/gsi/client'
    tag.onload = () => window.google ? resolve(window.google.accounts.id) : reject(new Error('no library'))
    tag.onerror = () => reject(new Error('blocked'))
    document.head.append(tag)
  }).catch(error => { script = null; throw error })
  return script
}
