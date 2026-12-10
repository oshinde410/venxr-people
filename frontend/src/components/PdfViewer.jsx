import { useEffect, useRef, useState } from 'react'
import { getDocument, GlobalWorkerOptions } from 'pdfjs-dist'
import workerUrl from 'pdfjs-dist/build/pdf.worker.min.mjs?url'
import { api, errorMessage } from '../api/client'
import { Alert, Spinner } from './ui'

GlobalWorkerOptions.workerSrc = workerUrl

/**
 * Renders a PDF inside the app with pdf.js. Mobile browsers (Android Chrome, iOS Safari)
 * do not reliably show PDFs inside an <iframe>, so we draw each page onto a canvas.
 */
export default function PdfViewer({ url }) {
  const container = useRef(null)
  const [state, setState] = useState({ loading: true, error: null, pages: 0 })

  useEffect(() => {
    let cancelled = false
    let doc = null
    const el = container.current
    el.innerHTML = ''
    setState({ loading: true, error: null, pages: 0 })
    ;(async () => {
      try {
        const res = await api.get(url, { responseType: 'arraybuffer' })
        doc = await getDocument({ data: new Uint8Array(res.data) }).promise
        if (cancelled) return
        setState({ loading: false, error: null, pages: doc.numPages })
        const width = el.clientWidth || 600
        for (let n = 1; n <= doc.numPages && !cancelled; n++) {
          const page = await doc.getPage(n)
          const base = page.getViewport({ scale: 1 })
          const ratio = window.devicePixelRatio || 1
          const viewport = page.getViewport({ scale: (width / base.width) * ratio })
          const canvas = document.createElement('canvas')
          canvas.width = viewport.width
          canvas.height = viewport.height
          canvas.setAttribute('aria-label', `Page ${n}`)
          el.appendChild(canvas)
          await page.render({ canvas, viewport }).promise
        }
      } catch (e) {
        if (!cancelled) setState({ loading: false, error: e.response ? errorMessage(e) : 'Could not display this PDF.', pages: 0 })
      }
    })()
    return () => { cancelled = true; doc?.destroy() }
  }, [url])

  return (
    <div>
      {state.loading && <Spinner label="Opening document…" />}
      {state.error && <Alert tone="danger">{state.error}</Alert>}
      <div ref={container} className="pdf-pages" />
    </div>
  )
}
