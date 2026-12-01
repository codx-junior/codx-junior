import { useState } from 'react'
import { useNavigate } from 'react-router-dom'
import {
  Activity,
  ArrowRight,
  ArrowUpRight,
  CalendarClock,
  Check,
  ChevronRight,
  CircleAlert,
  CircleDashed,
  Clock3,
  CloudCog,
  GitBranch,
  Radio,
  ServerCog,
  ShieldCheck,
  Sparkles,
  TerminalSquare,
  X,
} from 'lucide-react'
import { PageHeader } from '../components/PageHeader'
import { StatusChip } from '../components/StatusChip'
import { Sparkline } from '../components/Sparkline'
import { Avatar } from '../components/Avatar'
import { useApp } from '../context/AppContext'
import { incidents, integrations, pipelines, services } from '../mock/data'

const serviceStatusTone = (status: string) =>
  status === 'healthy' ? 'success' : status === 'degraded' ? 'warning' : 'info'

const stageIcon = (status: string) => {
  if (status === 'passed') return <Check size={11} />
  if (status === 'blocked') return <X size={11} />
  if (status === 'pending') return <Clock3 size={11} />
  return <CircleDashed size={11} />
}

export function OperationsPage() {
  const navigate = useNavigate()
  const { notify, openWithPrompt } = useApp()
  const [selectedPipelineId, setSelectedPipelineId] = useState(pipelines[0].id)
  const pipeline = pipelines.find((item) => item.id === selectedPipelineId) ?? pipelines[0]
  const openIncidents = incidents.filter((incident) => incident.status !== 'Resolved')

  return (
    <>
      <PageHeader
        eyebrow="IT operations · production floor"
        title={
          <>
            Production is a
            <br />
            <em>product.</em>
          </>
        }
        description="One control plane for the estate, the release train and the incidents that matter. Central IT sets the rails; the company ships on them."
        actions={
          <>
            <button className="button button--ghost" onClick={() => notify('Change calendar opened. Next window tonight 22:00–23:00.')}>
              <CalendarClock size={15} /> Change calendar
            </button>
            <button className="button button--dark" onClick={() => navigate('/governance')}>
              <CircleAlert size={15} /> Incident room
            </button>
          </>
        }
      />

      <section className="ops-metrics">
        <div className="ops-metric">
          <span>Availability · 30d</span>
          <strong>99.98%</strong>
          <small className="trend-good">target 99.95%</small>
          <Sparkline values={[42, 44, 43, 46, 45, 47, 46, 48, 47, 49, 48, 50]} color="var(--success)" width={80} height={24} />
        </div>
        <div className="ops-metric">
          <span>Deployments · this week</span>
          <strong>34</strong>
          <small>18 services · 6 clusters</small>
          <Sparkline values={[24, 28, 21, 31, 29, 32, 34]} color="var(--accent)" width={80} height={24} />
        </div>
        <div className="ops-metric">
          <span>Open incidents</span>
          <strong>{openIncidents.length}</strong>
          <small className="trend-warn">1 SEV-2 · 1 SEV-3</small>
          <Sparkline values={[5, 4, 3, 4, 3, 2, 2]} color="var(--warning)" width={80} height={24} />
        </div>
        <div className="ops-metric">
          <span>Mean time to restore</span>
          <strong>14m</strong>
          <small className="trend-good">−6m vs last month</small>
          <Sparkline values={[26, 25, 23, 24, 19, 17, 14]} color="var(--success)" width={80} height={24} />
        </div>
      </section>

      <div className="ops-top">
        <section className="card environments-card">
          <header className="card__header">
            <div>
              <p className="eyebrow">Estate</p>
              <h2 className="card__title">Three lanes, one standard</h2>
            </div>
            <span className="live-label">
              <span className="live-dot" /> observing
            </span>
          </header>
          <div className="environment-grid">
            <div className="environment">
              <div className="environment__head">
                <span className="environment__name">
                  <span className="env-dot env-dot--prod" /> Production
                </span>
                <StatusChip tone="success" dot>
                  healthy
                </StatusChip>
              </div>
              <strong>2026.11.4</strong>
              <div className="environment__meta">
                <span>42 services</span>
                <span>0 drift</span>
                <span>EU-west + US-east</span>
              </div>
              <div className="environment__bar">
                <span style={{ width: '99.98%' }} />
              </div>
              <small>99.98% availability · 18 deploys this week</small>
            </div>
            <div className="environment">
              <div className="environment__head">
                <span className="environment__name">
                  <span className="env-dot env-dot--stage" /> Staging
                </span>
                <StatusChip tone="success" dot>
                  healthy
                </StatusChip>
              </div>
              <strong>2026.11.6-rc2</strong>
              <div className="environment__meta">
                <span>38 services</span>
                <span>2 drift</span>
                <span>synthetic data</span>
              </div>
              <div className="environment__bar">
                <span style={{ width: '96%' }} />
              </div>
              <small>2 releases waiting · Atlas change approval</small>
            </div>
            <div className="environment">
              <div className="environment__head">
                <span className="environment__name">
                  <span className="env-dot env-dot--dev" /> Development
                </span>
                <StatusChip tone="info" dot>
                  sandboxes
                </StatusChip>
              </div>
              <strong>6 active</strong>
              <div className="environment__meta">
                <span>ephemeral</span>
                <span>1 expiring</span>
                <span>no production data</span>
              </div>
              <div className="environment__bar">
                <span style={{ width: '72%' }} />
              </div>
              <small>Junior and developers own the lane</small>
            </div>
          </div>
          <footer className="card__footer">
            <span>Environment promotion is a signed artifact, never a rebuilt image.</span>
            <button className="text-link" onClick={() => notify('Environment policy opened.')}>
              Promotion rules <ArrowRight size={14} />
            </button>
          </footer>
        </section>

        <section className="card oncall-card">
          <header className="card__header">
            <div>
              <p className="eyebrow">On-call · platform</p>
              <h2 className="card__title">Daniel Okafor</h2>
            </div>
            <span className="oncall-pulse">
              <span className="live-dot" /> live
            </span>
          </header>
          <div className="oncall-person">
            <Avatar name="Daniel Okafor" size="lg" />
            <div>
              <strong>Central IT · platform</strong>
              <small>Rotation ends in 6h 12m</small>
            </div>
            <button className="icon-link" aria-label="Contact on-call" onClick={() => notify('On-call paged.')}>
              <ArrowUpRight size={15} />
            </button>
          </div>
          <div className="oncall-incident">
            <div className="oncall-incident__head">
              <span className="severity severity--sev-2">SEV-2</span>
              <span>INC-318 · 42m</span>
            </div>
            <strong>Helix partner API latency</strong>
            <p>3 enterprise accounts degraded. Rollback staged and ready.</p>
            <div className="oncall-incident__foot">
              <StatusChip tone="warning" dot>
                mitigating
              </StatusChip>
              <button className="text-link" onClick={() => openWithPrompt('Give me the current Helix incident status and next action')}>
                Ask Junior <Sparkles size={12} />
              </button>
            </div>
          </div>
          <div className="oncall-stats">
            <div>
              <span>Open</span>
              <strong>2</strong>
            </div>
            <div>
              <span>MTTR</span>
              <strong>14m</strong>
            </div>
            <div>
              <span>Page load</span>
              <strong>0.8</strong>
            </div>
          </div>
        </section>
      </div>

      <section className="card pipelines-card">
        <header className="card__header">
          <div>
            <p className="eyebrow">Release trains</p>
            <h2 className="card__title">Build once. Prove everything. Then promote.</h2>
          </div>
          <button className="text-link" onClick={() => notify('Release ledger exported.')}>
            Release ledger <ArrowRight size={14} />
          </button>
        </header>
        <div className="pipeline-layout">
          <div className="pipeline-rail" role="tablist" aria-label="Release pipelines">
            {pipelines.map((item) => (
              <button
                className={`pipeline-tab ${item.id === pipeline.id ? 'is-active' : ''}`}
                key={item.id}
                role="tab"
                aria-selected={item.id === pipeline.id}
                onClick={() => setSelectedPipelineId(item.id)}
              >
                <span className="pipeline-tab__top">
                  <strong>{item.app}</strong>
                  <span className={`pipeline-state pipeline-state--${item.state}`}>
                    {item.state === 'blocked' ? 'blocked' : item.state === 'passed' ? 'live' : item.state}
                  </span>
                </span>
                <span className="pipeline-tab__meta">
                  {item.version} · {item.environment}
                </span>
                <span className="pipeline-tab__commit">
                  <GitBranch size={11} /> {item.commit}
                </span>
              </button>
            ))}
          </div>

          <div className="pipeline-detail">
            <div className="pipeline-detail__head">
              <div>
                <div className="pipeline-detail__title">
                  <h3>{pipeline.app}</h3>
                  <StatusChip tone={pipeline.state === 'blocked' ? 'danger' : 'success'} dot>
                    {pipeline.state === 'blocked' ? 'blocked' : 'live'}
                  </StatusChip>
                </div>
                <p>
                  {pipeline.version} → {pipeline.environment} · commit {pipeline.commit}
                </p>
              </div>
              <div className="pipeline-detail__actions">
                <button className="button button--ghost button--small" onClick={() => notify('Evidence bundle opened in a new pane.')}>
                  Evidence
                </button>
                <button
                  className="button button--dark button--small"
                  onClick={() => navigate('/governance')}
                >
                  {pipeline.state === 'blocked' ? 'Unblock release' : 'View run'} <ArrowRight size={14} />
                </button>
              </div>
            </div>

            <div className="pipeline-stages">
              {pipeline.stages.map((stage, index) => (
                <div className={`pipeline-stage pipeline-stage--${stage.status}`} key={stage.name}>
                  <span className="pipeline-stage__node">{stageIcon(stage.status)}</span>
                  <span className="pipeline-stage__copy">
                    <strong>{stage.name}</strong>
                    <small>{stage.detail}</small>
                    <em>{stage.duration}</em>
                  </span>
                  {index < pipeline.stages.length - 1 && <span className="pipeline-stage__line" />}
                </div>
              ))}
            </div>

            <div className="pipeline-gate">
              <span className="pipeline-gate__icon">
                {pipeline.state === 'blocked' ? <CircleAlert size={17} /> : <ShieldCheck size={17} />}
              </span>
              <div>
                <strong>{pipeline.gate}</strong>
                <p>
                  {pipeline.state === 'blocked'
                    ? 'Release is frozen until the named gate above is cleared. No override path exists in the UI.'
                    : 'All gates cleared. The release is live and observed against the error budget.'}
                </p>
              </div>
              <span className="pipeline-gate__stamp">
                <ShieldCheck size={12} /> evidence signed
              </span>
            </div>
          </div>
        </div>
      </section>

      <div className="ops-bottom">
        <section className="card services-card">
          <header className="card__header">
            <div>
              <p className="eyebrow">Live estate</p>
              <h2 className="card__title">Service health</h2>
            </div>
            <span className="service-count">42 services</span>
          </header>
          <div className="service-table">
            <div className="service-table__head">
              <span>Service</span>
              <span>Status</span>
              <span>Availability</span>
              <span>Latency</span>
              <span>Errors</span>
              <span>Version</span>
            </div>
            {services.map((service) => (
              <button className="service-row" key={service.name} onClick={() => notify(`${service.name} opened in observability.`, 'info')}>
                <span className="service-row__name">
                  <span className={`service-dot service-dot--${service.status}`} />
                  <strong>{service.name}</strong>
                  <small>{service.domain}</small>
                </span>
                <StatusChip tone={serviceStatusTone(service.status)} dot>
                  {service.status}
                </StatusChip>
                <span>{service.availability}</span>
                <span>{service.latency}</span>
                <span className={service.errorRate > '0.1%' ? 'trend-warn' : ''}>{service.errorRate}</span>
                <span className="mono">{service.version}</span>
              </button>
            ))}
          </div>
          <footer className="card__footer">
            <span>1 service in maintenance · no customer impact</span>
            <button className="text-link" onClick={() => notify('Observability workspace opened.')}>
              Open Grafana <ArrowUpRight size={13} />
            </button>
          </footer>
        </section>

        <div className="ops-side">
          <section className="card integrations-card">
            <header className="card__header">
              <div>
                <p className="eyebrow">Toolchain</p>
                <h2 className="card__title">Wired, not bolted</h2>
              </div>
              <span className="service-count">8 connected</span>
            </header>
            <div className="integration-grid">
              {integrations.map((integration) => (
                <button className="integration" key={integration.name} onClick={() => notify(`${integration.name} connection details opened.`, 'info')}>
                  <span className={`integration__glyph integration__glyph--${integration.status}`}>
                    {integration.glyph}
                  </span>
                  <span className="integration__copy">
                    <strong>{integration.name}</strong>
                    <small>{integration.category}</small>
                    <em>{integration.detail}</em>
                  </span>
                  <span className={`integration__status integration__status--${integration.status}`} title={integration.status} />
                </button>
              ))}
            </div>
            <footer className="card__footer">
              <span>Credentials stay in Vault. No connector holds a static secret.</span>
            </footer>
          </section>

          <section className="card incident-room-card">
            <header className="card__header">
              <div>
                <p className="eyebrow">Open incidents</p>
                <h2 className="card__title">Worth your attention</h2>
              </div>
              <Radio size={16} className="muted-icon" />
            </header>
            <div className="incident-room-list">
              {incidents.map((incident) => (
                <button className="incident-room-row" key={incident.id} onClick={() => navigate('/governance')}>
                  <span className={`severity severity--${incident.severity.toLowerCase()}`}>{incident.severity}</span>
                  <span>
                    <strong>{incident.title}</strong>
                    <small>{incident.id} · {incident.service} · {incident.started}</small>
                  </span>
                  <ChevronRight size={14} />
                </button>
              ))}
            </div>
            <footer className="card__footer">
              <span>Next update in 18m.</span>
              <button className="text-link" onClick={() => notify('Incident channel opened.')}>
                Open channel <ArrowRight size={14} />
              </button>
            </footer>
          </section>
        </div>
      </div>

      <section className="ops-terminal">
        <div className="ops-terminal__head">
          <span>
            <TerminalSquare size={15} /> Live telemetry · last 5 minutes
          </span>
          <span className="live-label">
            <span className="live-dot" /> streaming
          </span>
        </div>
        <div className="ops-terminal__body">
          <span className="mono ops-terminal__time">09:41:18</span>
          <span className="ops-terminal__level ops-terminal__level--info">INFO</span>
          <span>policy-gate · release=atlas-2.14.0 decision=pending reason=change_approval</span>
          <span className="mono ops-terminal__time">09:41:22</span>
          <span className="ops-terminal__level ops-terminal__level--warn">WARN</span>
          <span>helix-worker · latency_p95=1.42s budget=1.20s region=eu-west-1</span>
          <span className="mono ops-terminal__time">09:41:27</span>
          <span className="ops-terminal__level ops-terminal__level--ok">PASS</span>
          <span>guardian-web · finding=fnd-879 status=remediated evidence=bundle-7841</span>
          <span className="mono ops-terminal__time">09:41:31</span>
          <span className="ops-terminal__level ops-terminal__level--info">INFO</span>
          <span>junior · decision=DEC-241 evidence_ready=true queue=executive</span>
        </div>
        <div className="ops-terminal__foot">
          <span><Activity size={13} /> 99.98% of telemetry within budget</span>
          <button className="text-link" onClick={() => navigate('/studio')}>
            Open full logs in Studio <ArrowRight size={13} />
          </button>
        </div>
      </section>

      <div className="page-footnote">
        <CloudCog size={14} />
        <span>
          Production data is mocked. The platform in production would read from the same connectors and
          policies the departments use — no shadow dashboard, no hand-maintained status.
        </span>
        <span className="page-footnote__right">
          <ServerCog size={13} /> estate snapshot 09:41:58
        </span>
      </div>
    </>
  )
}
