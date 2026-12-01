import { useEffect, useRef, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import {
  ArrowRight,
  Check,
  ChevronDown,
  ChevronRight,
  Circle,
  CircleAlert,
  ClipboardCheck,
  Code2,
  Copy,
  ExternalLink,
  FileCode2,
  FileText,
  FolderOpen,
  GitBranch,
  GitPullRequest,
  Globe2,
  ChevronRight as ChevronRightIcon,
  Play,
  Sparkles,
  TerminalSquare,
  Users,
} from 'lucide-react'
import { PageHeader } from '../components/PageHeader'
import { StatusChip } from '../components/StatusChip'
import { Avatar, AvatarStack } from '../components/Avatar'
import { JuniorEye } from '../components/JuniorEye'
import { Modal } from '../components/Modal'
import { useApp } from '../context/AppContext'
import { checks, codeLines, sessionTimeline, terminalLogs } from '../mock/data'

type StudioTab = 'editor' | 'logs' | 'preview'

const tabItems: { id: StudioTab; label: string; icon: typeof Code2 }[] = [
  { id: 'editor', label: 'Editor', icon: Code2 },
  { id: 'logs', label: 'Logs & terminal', icon: TerminalSquare },
  { id: 'preview', label: 'Preview', icon: Globe2 },
]

const tree = [
  { name: 'atlas-experience', type: 'root' },
  { name: 'src', type: 'folder' },
  { name: 'auth', type: 'folder' },
  { name: 'session.ts', type: 'file', selected: true, changed: true },
  { name: 'refresh.test.ts', type: 'file', changed: true },
  { name: 'audit.ts', type: 'file' },
  { name: 'components', type: 'folder' },
  { name: 'account-overview.tsx', type: 'file' },
  { name: 'package.json', type: 'file' },
]

const logTone: Record<string, string> = {
  dim: 'log--dim',
  info: 'log--info',
  pass: 'log--pass',
  warn: 'log--warn',
}

export function StudioPage() {
  const navigate = useNavigate()
  const { openWithPrompt, notify } = useApp()
  const [tab, setTab] = useState<StudioTab>('editor')
  const [ideOpen, setIdeOpen] = useState(false)
  const [follow, setFollow] = useState(true)
  const [shareOpen, setShareOpen] = useState(false)
  const ideRef = useRef<HTMLDivElement>(null)

  useEffect(() => {
    const onClick = (event: MouseEvent) => {
      if (ideRef.current && !ideRef.current.contains(event.target as Node)) setIdeOpen(false)
    }
    document.addEventListener('mousedown', onClick)
    return () => document.removeEventListener('mousedown', onClick)
  }, [])

  const launchIde = (ide: string) => {
    setIdeOpen(false)
    notify(`${ide} workspace link prepared with the current branch and environment.`, 'info')
  }

  return (
    <>
      <PageHeader
        eyebrow="Coworking studio · live session 04"
        title={
          <>
            The fix, <em>in the open.</em>
          </>
        }
        description="Noah, Junior and the QA agent are in the same session. Every edit, test and guardian verdict is on the table."
        actions={
          <>
            <button className="button button--ghost" onClick={() => navigate('/delivery')}>
              <FileText size={15} /> ATL-142 ticket
            </button>
            <button className="button button--dark" onClick={() => setShareOpen(true)}>
              <Users size={15} /> Share session
            </button>
          </>
        }
      />

      <div className="session-bar">
        <div className="session-bar__left">
          <StatusChip tone="success" dot>
            live
          </StatusChip>
          <div className="session-bar__repo">
            <strong>northstar/atlas-experience</strong>
            <span>
              <GitBranch size={12} /> feat/atlas-sso-refresh
              <i>·</i>
              sandbox · eu-west-1
            </span>
          </div>
        </div>
        <div className="session-bar__center">
          <button className="session-chip" onClick={() => openWithPrompt('Explain what changed in ATL-142')}>
            <Sparkles size={13} /> 3 edits
          </button>
          <span className="session-chip session-chip--static">
            <ClipboardCheck size={13} /> 18/18 tests
          </span>
          <span className="session-chip session-chip--warn">
            <CircleAlert size={13} /> 1 guardian note
          </span>
        </div>
        <div className="session-bar__right">
          <AvatarStack names={['Noah Park', 'Maya Chen', 'Junior', 'QA agent']} max={4} />
          <div className="ide-switcher" ref={ideRef}>
            <button className="button button--dark button--small" onClick={() => setIdeOpen((current) => !current)}>
              <ExternalLink size={14} /> Open in IDE <ChevronDown size={13} />
            </button>
            {ideOpen && (
              <div className="ide-menu">
                <button onClick={() => launchIde('VSCodium')}>
                  <span className="ide-menu__glyph">VS</span>
                  <span>
                    <strong>VSCodium</strong>
                    <small>Browser workspace</small>
                  </span>
                  <ChevronRight size={13} />
                </button>
                <button onClick={() => launchIde('IntelliJ IDEA')}>
                  <span className="ide-menu__glyph ide-menu__glyph--jetbrains">IJ</span>
                  <span>
                    <strong>IntelliJ IDEA</strong>
                    <small>JetBrains Gateway</small>
                  </span>
                  <ChevronRight size={13} />
                </button>
                <button onClick={() => launchIde('Terminal')}>
                  <span className="ide-menu__glyph ide-menu__glyph--terminal">&gt;_</span>
                  <span>
                    <strong>Terminal</strong>
                    <small>Web shell</small>
                  </span>
                  <ChevronRight size={13} />
                </button>
              </div>
            )}
          </div>
        </div>
      </div>

      <div className="studio-layout">
        <section className="workspace-panel">
          <div className="workspace-tabs">
            <div className="workspace-tabs__items" role="tablist" aria-label="Workspace view">
              {tabItems.map((item) => (
                <button
                  key={item.id}
                  role="tab"
                  aria-selected={tab === item.id}
                  className={`workspace-tab ${tab === item.id ? 'is-active' : ''}`}
                  onClick={() => setTab(item.id)}
                >
                  <item.icon size={14} />
                  {item.label}
                  {item.id === 'logs' && <span className="workspace-tab__badge">live</span>}
                </button>
              ))}
            </div>
            <div className="workspace-tabs__meta">
              <span>
                <GitBranch size={12} /> main · 3 files changed
              </span>
              <button className="icon-link" aria-label="Open Git review" onClick={() => notify('Git review opened on the task branch.', 'info')}>
                <GitPullRequest size={15} />
              </button>
            </div>
          </div>

          {tab === 'editor' && (
            <div className="editor-pane">
              <aside className="file-tree" aria-label="Project files">
                <div className="file-tree__head">
                  <span>Explorer</span>
                  <button className="file-tree__more" aria-label="More file actions">···</button>
                </div>
                {tree.map((node, index) => (
                  <div
                    key={node.name}
                    className={`tree-node tree-node--${node.type} ${'selected' in node && node.selected ? 'is-selected' : ''} ${'changed' in node && node.changed ? 'is-changed' : ''}`}
                    style={{ paddingLeft: `${8 + (node.type === 'root' ? 0 : node.name === 'src' || node.name === 'components' ? 12 : node.name === 'auth' ? 24 : node.type === 'file' ? 24 : 24)}px` }}
                  >
                    {node.type === 'folder' ? (
                      <FolderOpen size={13} />
                    ) : node.type === 'file' ? (
                      <FileCode2 size={13} />
                    ) : (
                      <ChevronDown size={12} />
                    )}
                    <span>{node.name}</span>
                    {'changed' in node && node.changed && <i className="tree-node__change">M</i>}
                    {node.name === 'session.ts' && <i className="tree-node__dot" />}
                    {index === 0 && <ChevronRightIcon size={12} className="tree-node__end" />}
                  </div>
                ))}
              </aside>

              <div className="code-pane">
                <div className="code-tabs">
                  <div className="code-tab is-active">
                    <span className="code-tab__icon">TS</span> session.ts <span className="code-tab__dirty">●</span>
                  </div>
                  <div className="code-tab">
                    <span className="code-tab__icon">TS</span> refresh.test.ts
                  </div>
                </div>
                <div className="code-editor">
                  {codeLines.map((line) => (
                    <div className={`code-line ${line.highlight ? 'is-highlight' : ''}`} key={line.n}>
                      <span className="code-line__num">{line.n}</span>
                      <span className="code-line__text">
                        {line.tokens.map((token, index) => (
                          <span className={token.kind ? `tok tok--${token.kind}` : ''} key={`${line.n}-${index}`}>
                            {token.text}
                          </span>
                        ))}
                      </span>
                    </div>
                  ))}
                </div>
                <footer className="code-status">
                  <span>
                    <GitBranch size={12} /> feat/atlas-sso-refresh*
                  </span>
                  <span>TypeScript</span>
                  <span>Ln 20, Col 5</span>
                  <span className="code-status__right">
                    <CircleAlert size={12} /> 1 guardian note
                  </span>
                </footer>
              </div>
            </div>
          )}

          {tab === 'logs' && (
            <div className="logs-pane">
              <div className="logs-toolbar">
                <div>
                  <strong>atlas-experience · test session</strong>
                  <span>bash · /workspace/atlas-experience</span>
                </div>
                <div>
                  <button
                    className={`follow-toggle ${follow ? 'is-active' : ''}`}
                    onClick={() => setFollow((current) => !current)}
                  >
                    <span className="live-dot" /> Follow
                  </button>
                  <button className="icon-button icon-button--dark" aria-label="Copy logs" onClick={() => notify('Logs copied.')}>
                    <Copy size={14} />
                  </button>
                  <button className="icon-button icon-button--dark" aria-label="Run command" onClick={() => notify('Terminal accepts commands in the developer workspace.', 'info')}>
                    <Play size={14} />
                  </button>
                </div>
              </div>
              <div className="log-stream">
                {terminalLogs.map((log, index) => (
                  <div className={`log-line ${logTone[log.level]}`} key={`${log.time}-${index}`}>
                    <span className="log-line__time">{log.time}</span>
                    <span className="log-line__chevron">›</span>
                    <span>{log.text}</span>
                  </div>
                ))}
                <div className="log-line log-line--prompt">
                  <span className="log-line__time">09:40:10</span>
                  <span className="log-line__chevron">$</span>
                  <span className="log-cursor" />
                </div>
              </div>
              <div className="logs-status">
                <span>
                  <span className="live-dot" /> Session connected · 2 workers
                </span>
                <span>UTF-8 · zsh · sandbox</span>
              </div>
            </div>
          )}

          {tab === 'preview' && (
            <div className="preview-pane">
              <div className="preview-toolbar">
                <span className="preview-controls">
                  <i /> <i /> <i />
                </span>
                <span className="preview-url">
                  <span className="preview-url__lock">◆</span> atlas.sandbox.northstar.group/account
                </span>
                <button className="icon-button" aria-label="Refresh preview" onClick={() => notify('Preview refreshed.')}>
                  <Play size={14} />
                </button>
              </div>
              <div className="app-preview">
                <header className="app-preview__nav">
                  <strong>ATLAS</strong>
                  <nav>
                    <span>Overview</span>
                    <span>Orders</span>
                    <span className="is-active">Account</span>
                    <span>Support</span>
                  </nav>
                  <span className="app-preview__avatar">MC</span>
                </header>
                <div className="app-preview__body">
                  <p className="eyebrow">Account · Northstar customer</p>
                  <h2>Good morning, Maya.</h2>
                  <p className="app-preview__sub">Your services are running smoothly. One invoice needs attention.</p>
                  <div className="app-preview__cards">
                    <div className="app-preview__card app-preview__card--dark">
                      <span>Plan</span>
                      <strong>Enterprise</strong>
                      <small>Renews 1 Jan 2027</small>
                    </div>
                    <div className="app-preview__card">
                      <span>Open orders</span>
                      <strong>3</strong>
                      <small>2 in fulfilment</small>
                    </div>
                    <div className="app-preview__card">
                      <span>Support</span>
                      <strong>Healthy</strong>
                      <small>Last reply 4m ago</small>
                    </div>
                  </div>
                  <div className="app-preview__session">
                    <div>
                      <span className="app-preview__label">Session refreshed silently</span>
                      <strong>You stayed signed in.</strong>
                      <small>Fixed by ATL-142 · 09:41</small>
                    </div>
                    <StatusChip tone="success" dot>
                      verified
                    </StatusChip>
                  </div>
                </div>
              </div>
              <div className="preview-foot">
                <span>
                  <Globe2 size={13} /> Sandbox preview · no production data
                </span>
                <button className="text-link" onClick={() => notify('Preview opened in a new tab.')}>
                  Open full preview <ArrowRight size={13} />
                </button>
              </div>
            </div>
          )}
        </section>

        <aside className="session-rail">
          <section className="rail-card ticket-summary">
            <header className="rail-card__head">
              <span className="eyebrow">Ticket</span>
              <button className="text-link" onClick={() => navigate('/delivery')}>
                ATL-142 <ArrowRight size={12} />
              </button>
            </header>
            <h2>Refresh SSO session before token expiry</h2>
            <div className="ticket-summary__meta">
              <StatusChip tone="danger">P1</StatusChip>
              <StatusChip tone="warning">1 guardian note</StatusChip>
              <span>Due today</span>
            </div>
            <div className="ticket-summary__owners">
              <AvatarStack names={['Noah Park', 'Junior', 'QA agent']} max={3} />
              <span>3 collaborators</span>
            </div>
          </section>

          <section className="rail-card checks-card">
            <header className="rail-card__head">
              <span className="eyebrow">Delivery gates</span>
              <span className="checks-card__count">
                {checks.filter((check) => check.status === 'passed').length}/{checks.length}
              </span>
            </header>
            <div className="check-list">
              {checks.map((check) => (
                <div className={`check-row check-row--${check.status}`} key={check.name}>
                  <span className="check-row__icon">
                    {check.status === 'passed' ? (
                      <Check size={12} />
                    ) : check.status === 'warning' ? (
                      <CircleAlert size={12} />
                    ) : (
                      <Circle size={12} className="check-spinner" />
                    )}
                  </span>
                  <span className="check-row__copy">
                    <strong>{check.name}</strong>
                    <small>{check.detail}</small>
                  </span>
                  <span className="check-row__time">{check.time}</span>
                </div>
              ))}
            </div>
            <button className="rail-link" onClick={() => notify('Evidence bundle opened for ATL-142.', 'info')}>
              <ClipboardCheck size={14} /> Open evidence bundle <ChevronRight size={13} />
            </button>
          </section>

          <section className="rail-card timeline-card">
            <header className="rail-card__head">
              <span className="eyebrow">Junior session</span>
              <span className="live-label">
                <span className="live-dot" /> live
              </span>
            </header>
            <div className="session-timeline">
              {sessionTimeline.map((item) => (
                <div className={`timeline-event timeline-event--${item.kind}`} key={`${item.time}-${item.text}`}>
                  <span className="timeline-event__time">{item.time}</span>
                  <span className="timeline-event__dot" />
                  <div>
                    <strong>{item.actor}</strong>
                    <p>{item.text}</p>
                  </div>
                </div>
              ))}
              <div className="timeline-event timeline-event--thinking">
                <span className="timeline-event__time">now</span>
                <span className="timeline-event__dot">
                  <JuniorEye size="xs" />
                </span>
                <div>
                  <strong>Junior</strong>
                  <p>Preparing the delivery contract for review…</p>
                </div>
              </div>
            </div>
            <button
              className="rail-link"
              onClick={() => openWithPrompt('Explain the guardian warning in ATL-142 and whether it blocks release')}
            >
              <Sparkles size={14} /> Ask Junior about this session <ChevronRight size={13} />
            </button>
          </section>

          <button className="rail-primary" onClick={() => notify('Draft PR #442 updated with the latest evidence.')}>
            <GitPullRequest size={15} /> Open draft PR <span>#442</span>
          </button>
        </aside>
      </div>

      <div className="page-footnote">
        <CircleAlert size={14} />
        <span>
          This is a mocked coworking surface. In production the same session opens in VSCodium or
          IntelliJ, while Junior, tests and governance remain visible beside the code.
        </span>
        <span className="page-footnote__right">
          <StaffNote /> Session 04 · started 09:28
        </span>
      </div>

      <Modal
        open={shareOpen}
        onClose={() => setShareOpen(false)}
        eyebrow="ATL-142 · coworking session"
        title="Invite someone into the work"
        footer={
          <>
            <button className="button button--ghost" onClick={() => setShareOpen(false)}>
              Cancel
            </button>
            <button
              className="button button--dark"
              onClick={() => {
                setShareOpen(false)
                notify('Session link copied. Access is scoped to the ticket and expires in 8h.')
              }}
            >
              <Copy size={15} /> Copy session link
            </button>
          </>
        }
      >
        <div className="share-session">
          <p>
            The session shares the ticket, branch, terminal and Junior context. Invitees cannot promote
            to production or read secrets outside the sandbox.
          </p>
          <label className="field">
            <span>Session link</span>
            <input readOnly value="https://junior.northstar.group/studio/ATL-142" />
          </label>
          <div className="share-session__people">
            <span>In session</span>
            <div>
              <Avatar name="Noah Park" size="sm" />
              <Avatar name="Maya Chen" size="sm" />
              <Avatar name="Junior" kind="junior" size="sm" />
              <Avatar name="QA agent" kind="agent" size="sm" />
            </div>
          </div>
          <div className="share-session__permissions">
            <StatusChip tone="info">view code</StatusChip>
            <StatusChip tone="info">run tests</StatusChip>
            <StatusChip tone="warning">no production access</StatusChip>
          </div>
        </div>
      </Modal>
    </>
  )
}

function StaffNote() {
  return <Users size={13} />
}
