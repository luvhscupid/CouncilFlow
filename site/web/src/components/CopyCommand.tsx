import { useState } from 'react'

export default function CopyCommand({ cmd, note, prompt = '$' }: { cmd: string; note?: string; prompt?: string }) {
  const [state, setState] = useState<'idle' | 'copied' | 'failed'>('idle')
  const copy = () =>
    navigator.clipboard.writeText(cmd).then(() => setState('copied'), () => setState('failed')).finally(() => setTimeout(() => setState('idle'), 2000))
  return (
    <div className="group rounded-xl border border-seam bg-graphite/60">
      <div className="flex items-start gap-3 p-4">
        <pre className="min-w-0 flex-1 overflow-x-auto font-mono text-sm leading-relaxed text-frost"><span aria-hidden="true" className="text-cyan select-none">{prompt} </span>{cmd}</pre>
        <button onClick={copy} className="min-h-9 shrink-0 rounded-md border border-seam px-3 text-sm text-silver hover:border-silver hover:text-frost">
          {state === 'copied' ? 'Copied' : state === 'failed' ? 'Select and copy' : 'Copy'}
        </button>
      </div>
      {note && <p className="border-t border-seam px-4 py-2 text-sm text-silver">{note}</p>}
      <span className="sr-only" aria-live="polite">{state === 'copied' ? 'Command copied' : ''}</span>
    </div>
  )
}
