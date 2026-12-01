import { useMemo, useState } from 'react'
import {
  ArrowRight,
  ArrowUpRight,
  Check,
  ChevronRight,
  CircleAlert,
  Download,
  FileCheck2,
  Fingerprint,
  LockKeyhole,
  ScanLine,
  ShieldCheck,
  Sparkles,
  TrendingUp,
  X,
} from 'lucide-react'
import { PageHeader } from '../components/PageHeader'
import { StatusChip, riskTone } from '../components/StatusChip'
import { Ring } from '../components/Ring'
import { ProgressBar } from '../components/ProgressBar'
import { Modal } from '../components/Modal'
import { Sparkline } from '../components/Sparkline'
import { useApp } from '../context/AppContext'
import { approveDecision } from '../mock/api'
import { auditEntries, decisions, findings, policies } from '../mock/data'
import type { Decision, Finding } from '../types'

const decisionTypes = {
  policy: 'Policy exception',
  scope: 'Scope decision',
  release: 'Release access',
  budget: 'Budget',
}

export function GovernancePage() {
  const { notify, openWithPrompt } = useApp()
  const [decisionState, setDecisionState] = useState<Record<string, Decision['status']>>(
    Object.fromEntries(decisions.map((decision) => [decision.id, decision.status])),
  )
  const [selectedDecision, setSelectedDecision] = useState<Decision | null>(null)
  const [selectedFinding, setSelectedFinding] = useState<Finding | null>(null)
  const [approving, setApproving] = useState(false)

  const openDecisions = useMemo(
    () => decisions.filter((decision) => decisionState[decision.id] === 'open'),
    [decisionState],
  )

  const approve = async () => {
    if (!selectedDecision || approving) return
    setApproving(true)
    await approveDecision(selectedDecision.id)
    setDecisionState((current) => ({ ...current, [selectedDecision.id]: 'approved' }))
    setApproving(false)
    setSelectedDecision(null)
    notify(`${selectedDecision.id} approved with evidence attached. Every downstream gate has been notified.`)
  }

  const defer = () => {
    if (!selectedDecision) return
    setDecisionState((current) => ({ ...current, [selectedDecision.id]: 'deferred' }))
    setSelectedDecision(null)
    notify(`${selectedDecision.id} deferred. The requesting team has been notified.`, 'warning')
  }

  return (
    <>
      <PageHeader
        eyebrow="Governance · central IT control plane"
        title={
          <>
            Move fast. Stay
            <br />
            <em>inside the lines.</em>
          </>
        }
        description="Departments own the outcome. Central IT owns the standard. Every gate, exception and decision is explicit, evidence-bound and auditable."
        actions={
          <>
            <button className="button button--ghost" onClick={() => notify('Audit chain exported for SIEM ingestion.')}>
              <Download size={15} /> Export audit
            </button>
            <button
              className="button button--dark"
              onClick={() => notify('Policy studio opens the versioned policy editor.')}
            >
              <FileCheck2 size={15} /> Policy studio
            </button>
          </>
        }
      />

      <div className="governance-top">
        <section className="posture-card">
          <div className="posture-card__head">
            <div>
              <p className="eyebrow eyebrow--light">Security posture</p>
              <h2>Controlled.</h2>
            </div>
            <StatusChip tone="success" dot>
              Grade A
            </StatusChip>
          </div>
          <div className="posture-card__body">
            <Ring
              value={94}
              size={126}
              stroke={7}
              label="94"
              sublabel="/ 100"
              tone="var(--acid)"
            />
            <div className="posture-card__stats">
              <div>
                <span>Critical</span>
                <strong>0</strong>
              </div>
              <div>
                <span>High</span>
                <strong>1</strong>
              </div>
              <div>
                <span>Medium</span>
                <strong>4</strong>
              </div>
              <div>
                <span>Exceptions</span>
                <strong>2</strong>
              </div>
            </div>
          </div>
          <div className="posture-card__trend">
            <div>
              <span>Posture trend · 90 days</span>
              <strong>
                <TrendingUp size={13} /> +7 pts
              </strong>
            </div>
            <Sparkline values={[81, 82, 84, 83, 85, 87, 86, 89, 90, 91, 92, 94]} color="var(--acid)" width={150} height={32} fill />
          </div>
          <div className="posture-card__footer">
            <span>
              <ScanLine size={13} /> Last scan 8m ago · 5,412 files
            </span>
            <button className="text-link text-link--light" onClick={() => notify('Security scan queued for all tier-1 projects.')}>
              Run scan <ArrowUpRight size={13} />
            </button>
          </div>
        </section>

        <section className="card approvals-card">
          <header className="card__header">
            <div>
              <p className="eyebrow">Human decision boundary</p>
              <h2 className="card__title">Waiting for you</h2>
            </div>
            <span className="count-badge count-badge--danger">{openDecisions.length}</span>
          </header>
          <div className="approval-list">
            {decisions.map((decision) => {
              const status = decisionState[decision.id]
              return (
                <button
                  className={`approval-row ${status !== 'open' ? 'is-resolved' : ''}`}
                  key={decision.id}
                  onClick={() => (status === 'open' ? setSelectedDecision(decision) : undefined)}
                  disabled={status !== 'open'}
                >
                  <span className="approval-row__type">{decisionTypes[decision.type]}</span>
                  <span className="approval-row__main">
                    <strong>{decision.title}</strong>
                    <small>
                      {decision.owner} · due {decision.due} · {decision.impact}
                    </small>
                  </span>
                  <span className="approval-row__risk">
                    <StatusChip tone={riskTone(decision.risk)}>{decision.risk}</StatusChip>
                  </span>
                  {status === 'open' ? (
                    <span className="approval-row__cta">
                      Review <ChevronRight size={14} />
                    </span>
                  ) : (
                    <StatusChip tone={status === 'approved' ? 'success' : 'neutral'} dot>
                      {status}
                    </StatusChip>
                  )}
                </button>
              )
            })}
          </div>
          <div className="approval-addendum">
            <span className="approval-addendum__icon">
              <ShieldCheck size={15} />
            </span>
            <p>
              <strong>CISO recommendation:</strong> approve DEC-241 with a 90-day expiry and field-level
              redaction. Rejecting it delays Helix by at least six days.
            </p>
          </div>
          <footer className="card__footer">
            <span className="muted">Decisions are bound to the evidence snapshot you see.</span>
            <button className="text-link" onClick={() => openWithPrompt('Summarise the open governance decisions')}>
              Ask Junior <Sparkles size={13} />
            </button>
          </footer>
        </section>
      </div>

      <div className="governance-grid">
        <section className="card policies-card">
          <header className="card__header">
            <div>
              <p className="eyebrow">Standards as code</p>
              <h2 className="card__title">The rules, executable</h2>
            </div>
            <StatusChip tone="success" dot>
              4 enforced
            </StatusChip>
          </header>
          <div className="policy-list">
            {policies.map((policy) => (
              <button className="policy-row" key={policy.id} onClick={() => notify(`${policy.name} v${policy.version} opened in policy studio.`, 'info')}>
                <span className="policy-row__icon">
                  {policy.enforcement === 'Automated' ? <LockKeyhole size={16} /> : <Fingerprint size={16} />}
                </span>
                <span className="policy-row__main">
                  <strong>
                    {policy.name} <em>{policy.version}</em>
                  </strong>
                  <small>
                    {policy.owner} · {policy.scope}
                  </small>
                </span>
                <span className="policy-row__coverage">
                  <span>{policy.coverage}%</span>
                  <ProgressBar
                    value={policy.coverage}
                    tone={policy.status === 'exception' ? 'warning' : 'success'}
                    thin
                  />
                </span>
                <StatusChip tone={policy.status === 'exception' ? 'warning' : 'success'} dot>
                  {policy.status}
                </StatusChip>
              </button>
            ))}
          </div>
          <footer className="card__footer">
            <span>Coverage is measured against the live estate, not a self-assessment.</span>
            <button className="text-link" onClick={() => notify('Policy change set opened. Requires CISO + CTO approval.')}>
              Change control <ArrowRight size={14} />
            </button>
          </footer>
        </section>

        <section className="card findings-card">
          <header className="card__header">
            <div>
              <p className="eyebrow">Guardian verdicts</p>
              <h2 className="card__title">Code guardians</h2>
            </div>
            <span className="count-badge">4</span>
          </header>
          <div className="finding-list">
            {findings.map((finding) => (
              <button className="finding-row" key={finding.id} onClick={() => setSelectedFinding(finding)}>
                <span className={`verdict verdict--${finding.verdict.toLowerCase()}`}>{finding.verdict}</span>
                <span className="finding-row__copy">
                  <strong>{finding.title}</strong>
                  <small>
                    <code>{finding.path}</code>
                  </small>
                  <span>{finding.guardian} · {finding.at}</span>
                </span>
                <StatusChip tone={finding.severity === 'high' ? 'danger' : finding.severity === 'medium' ? 'warning' : 'neutral'}>
                  {finding.severity}
                </StatusChip>
              </button>
            ))}
          </div>
          <footer className="card__footer">
            <span>Findings keep their fingerprint across rebases and refactors.</span>
            <button className="text-link" onClick={() => openWithPrompt('Explain the current guardian findings')}>
              Ask a guardian <Sparkles size={13} />
            </button>
          </footer>
        </section>
      </div>

      <div className="governance-grid governance-grid--bottom">
        <section className="card ladder-card">
          <header className="card__header">
            <div>
              <p className="eyebrow">Autonomy envelope</p>
              <h2 className="card__title">Trust is a ladder</h2>
            </div>
            <StatusChip tone="info" dot>
              review quarterly
            </StatusChip>
          </header>
          <p className="ladder-card__intro">
            Each department earns more autonomy by proving the previous rung. Junior can act alone only
            inside the envelope; everything beyond it becomes a human decision.
          </p>
          <div className="ladder">
            {[
              {
                num: '01',
                name: 'Explore',
                scope: 'Department',
                detail: 'Shape the outcome, use synthetic data, learn in a sandbox.',
                gate: 'No approval',
                tone: 'success',
                count: '38 requests',
              },
              {
                num: '02',
                name: 'Build',
                scope: 'Human + AI',
                detail: 'Code, tests and guardian checks run continuously.',
                gate: 'Automated checks',
                tone: 'success',
                count: '14 active builds',
              },
              {
                num: '03',
                name: 'Integrate',
                scope: 'Central IT',
                detail: 'Data contracts, connector certification and access review.',
                gate: 'Architecture review',
                tone: 'warning',
                count: '6 connectors',
              },
              {
                num: '04',
                name: 'Release',
                scope: 'Change board',
                detail: 'Production evidence, rollback plan and named operator.',
                gate: 'CAB approval',
                tone: 'danger',
                count: '2 approvals',
              },
            ].map((step) => (
              <div className={`ladder-step ladder-step--${step.tone}`} key={step.num}>
                <span className="ladder-step__num">{step.num}</span>
                <span className="ladder-step__scope">{step.scope}</span>
                <strong>{step.name}</strong>
                <p>{step.detail}</p>
                <div className="ladder-step__foot">
                  <span>{step.gate}</span>
                  <small>{step.count}</small>
                </div>
              </div>
            ))}
          </div>
          <div className="guardrail-note">
            <span>
              <LockKeyhole size={14} />
            </span>
            <p>
              <strong>Non-negotiable:</strong> production secrets, customer data exports, spending and
              external commitments always require a named human decision.
            </p>
          </div>
        </section>

        <section className="card audit-card">
          <header className="card__header">
            <div>
              <p className="eyebrow">Append-only ledger</p>
              <h2 className="card__title">Audit trail</h2>
            </div>
            <StatusChip tone="success" dot>
              verified
            </StatusChip>
          </header>
          <div className="audit-head">
            <span>Time</span>
            <span>Actor</span>
            <span>Action</span>
            <span>Hash</span>
          </div>
          <div className="audit-list">
            {auditEntries.map((entry) => (
              <div className="audit-row" key={entry.id}>
                <span className="audit-row__time">{entry.time}</span>
                <span className="audit-row__actor">{entry.actor}</span>
                <span className="audit-row__action">
                  <strong>{entry.action}</strong>
                  <small>{entry.target}</small>
                </span>
                <span className="audit-row__hash">{entry.hash}</span>
              </div>
            ))}
          </div>
          <footer className="card__footer">
            <span>9,941 entries · hash-chained · SIEM-ready</span>
            <button className="text-link" onClick={() => notify('Audit chain verified: 9,941 entries, 0 breaks.')}>
              Verify chain <ArrowRight size={14} />
            </button>
          </footer>
        </section>
      </div>

      <div className="page-footnote">
        <CircleAlert size={14} />
        <span>
          Governance here is static demo data. The production system binds each decision to a live policy
          version, evidence bundle and immutable audit entry.
        </span>
      </div>

      <Modal
        open={Boolean(selectedDecision)}
        onClose={() => setSelectedDecision(null)}
        eyebrow={selectedDecision ? `${selectedDecision.id} · ${decisionTypes[selectedDecision.type]}` : undefined}
        title={selectedDecision?.title ?? ''}
        size="lg"
        footer={
          selectedDecision && (
            <>
              <button className="button button--ghost" onClick={() => setSelectedDecision(null)}>
                Cancel
              </button>
              <button className="button button--ghost" onClick={defer}>
                Defer
              </button>
              <button className="button button--dark" onClick={() => void approve()} disabled={approving}>
                {approving ? 'Recording…' : 'Approve with conditions'} <Check size={15} />
              </button>
            </>
          )
        }
      >
        {selectedDecision && (
          <div className="decision-detail">
            <p className="decision-detail__context">{selectedDecision.context}</p>
            <div className="decision-detail__grid">
              <div>
                <span>Owner</span>
                <strong>{selectedDecision.owner}</strong>
              </div>
              <div>
                <span>Due</span>
                <strong>{selectedDecision.due}</strong>
              </div>
              <div>
                <span>Impact</span>
                <strong>{selectedDecision.impact}</strong>
              </div>
              <div>
                <span>Risk</span>
                <StatusChip tone={riskTone(selectedDecision.risk)}>{selectedDecision.risk} risk</StatusChip>
              </div>
            </div>
            <div className="decision-detail__section">
              <h3 className="detail-heading">Evidence in this decision</h3>
              <div className="evidence-list">
                {selectedDecision.evidence.map((item) => (
                  <span key={item}>
                    <FileCheck2 size={12} /> {item}
                  </span>
                ))}
              </div>
            </div>
            <div className="decision-detail__conditions">
              <h3 className="detail-heading">Conditions being applied</h3>
              <label>
                <span className="checklist__box">
                  <Check size={11} />
                </span>
                Scope is time-boxed to 90 days and reviewed by CISO
              </label>
              <label>
                <span className="checklist__box">
                  <Check size={11} />
                </span>
                Field-level redaction remains enforced at the connector boundary
              </label>
              <label>
                <span className="checklist__box">
                  <Check size={11} />
                </span>
                A named production operator is recorded before release
              </label>
            </div>
            <p className="decision-detail__trace">
              <Fingerprint size={14} /> This approval will be bound to evidence snapshot{' '}
              <code>ev-7841-30nov</code> and written to the audit ledger.
            </p>
          </div>
        )}
      </Modal>

      <Modal
        open={Boolean(selectedFinding)}
        onClose={() => setSelectedFinding(null)}
        eyebrow={selectedFinding ? `${selectedFinding.id} · ${selectedFinding.guardian}` : undefined}
        title={selectedFinding?.title ?? ''}
        footer={
          selectedFinding && (
            <>
              <button className="button button--ghost" onClick={() => setSelectedFinding(null)}>
                Close
              </button>
              <button
                className="button button--dark"
                onClick={() => {
                  notify(`Task created from ${selectedFinding.id}. Owner: Helix delivery team.`)
                  setSelectedFinding(null)
                }}
              >
                <ArrowRight size={15} /> Create remediation task
              </button>
            </>
          )
        }
      >
        {selectedFinding && (
          <div className="finding-detail">
            <div className="finding-detail__meta">
              <span className={`verdict verdict--${selectedFinding.verdict.toLowerCase()}`}>
                {selectedFinding.verdict}
              </span>
              <StatusChip
                tone={selectedFinding.severity === 'high' ? 'danger' : selectedFinding.severity === 'medium' ? 'warning' : 'neutral'}
              >
                {selectedFinding.severity}
              </StatusChip>
              <span>{selectedFinding.at}</span>
            </div>
            <code className="finding-detail__path">{selectedFinding.path}</code>
            <h3 className="detail-heading">Why this was flagged</h3>
            <p>{selectedFinding.remediation}</p>
            <h3 className="detail-heading">Remediation</h3>
            <div className="decision-detail__conditions">
              <label>
                <span className="checklist__box">
                  <Check size={11} />
                </span>
                Update the connector manifest and re-run the redaction test
              </label>
              <label>
                <span className="checklist__box">
                  <Check size={11} />
                </span>
                Re-run the CISO gate; no human override is available for this finding
              </label>
            </div>
            <p className="finding-detail__note">
              <X size={14} /> This finding blocks a production promotion until it is resolved or an
              explicit, time-boxed exception is approved.
            </p>
          </div>
        )}
      </Modal>
    </>
  )
}
