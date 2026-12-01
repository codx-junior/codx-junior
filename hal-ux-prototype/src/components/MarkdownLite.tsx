import type { ReactNode } from 'react'

function inline(text: string, keyPrefix: string): ReactNode[] {
  const pieces = text.split(/(\*\*[^*]+\*\*)/g)
  return pieces.map((piece, index) => {
    if (piece.startsWith('**') && piece.endsWith('**')) {
      return <strong key={`${keyPrefix}-${index}`}>{piece.slice(2, -2)}</strong>
    }
    return <span key={`${keyPrefix}-${index}`}>{piece}</span>
  })
}

export function MarkdownLite({ text }: { text: string }) {
  const lines = text.split('\n')
  return (
    <div className="rich-text">
      {lines.map((line, index) => {
        if (!line.trim()) return <span className="rich-text__gap" key={`gap-${index}`} />
        if (line.startsWith('• ') || /^\d+\.\s/.test(line)) {
          return (
            <div className="rich-text__bullet" key={`line-${index}`}>
              <span className="rich-text__marker">{line.startsWith('• ') ? '—' : line.match(/^\d+/)?.[0]}</span>
              <span>{inline(line.replace(/^•\s|^\d+\.\s/, ''), `line-${index}`)}</span>
            </div>
          )
        }
        return (
          <p className="rich-text__p" key={`line-${index}`}>
            {inline(line, `line-${index}`)}
          </p>
        )
      })}
    </div>
  )
}
