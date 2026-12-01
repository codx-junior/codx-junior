import { useState } from 'react'
import { useNavigate } from 'react-router-dom'
import {
  ArrowRight,
  CalendarDays,
  Check,
  ChevronRight,
  Clock3,
  FileText,
  ListChecks,
  Mic,
  Plus,
  Sparkles,
  Users,
  Video,
} from 'lucide-react'
import { PageHeader } from '../components/PageHeader'
import { StatusChip } from '../components/StatusChip'
import { Avatar, AvatarStack } from '../components/Avatar'
import { Modal } from '../components/Modal'
import { useApp } from '../context/AppContext'
import { meetings } from '../mock/data'
import type { Meeting } from '../types'

export function MeetingsPage() {
  const navigate = useNavigate()
  const { notify, openWithPrompt } = useApp()
  const [selected, setSelected] = useState<Meeting | null>(null)
  const today = meetings[0]
  const upcoming = meetings.filter((meeting) => meeting.status === 'upcoming')
  const past = meetings.filter((meeting) => meeting.status === 'past')

  return (
    <>
      <PageHeader
        eyebrow="Meetings & decisions · week 49"
        title={
          <>
            Decisions have
            <br />
            a <em>room.</em>
          </>
        }
        description="The meeting is where context becomes a decision. Junior prepares the evidence, captures the minutes and turns follow-ups into owned work."
        actions={
          <>
            <button className="button button--ghost" onClick={() => notify('Calendar view opened.')}>
              <CalendarDays size={15} /> Calendar
            </button>
            <button className="button button--dark" onClick={() => notify('New meeting setup opened.')}>
              <Plus size={16} /> New meeting
            </button>
          </>
        }
      />

      <section className="meeting-hero">
        <div className="meeting-hero__glow" aria-hidden="true" />
        <div className="meeting-hero__main">
          <div className="meeting-hero__eyebrow">
            <span className="meeting-live">
              <span className="live-dot" /> next room
            </span>
            <span>Today · 14:30 CET · 45 min</span>
          </div>
          <h2>{today.title}</h2>
          <p>
            The quarter turns on two decisions. Junior has prepared the evidence, the trade-offs and the
            one-page brief.
          </p>
          <div className="meeting-hero__agenda">
            {today.agenda.map((item, index) => (
              <span key={item}>
                <i>0{index + 1}</i> {item}
              </span>
            ))}
          </div>
          <div className="meeting-hero__actions">
            <button className="button button--light" onClick={() => notify('Joining the Q4 Portfolio Steering room…')}>
              <Video size={15} /> Join room
            </button>
            <button
              className="button button--outline-light"
              onClick={() => openWithPrompt('Prepare me for the Q4 Portfolio Steering meeting')}
            >
              <Sparkles size={15} /> Ask Junior to prepare
            </button>
          </div>
        </div>
        <aside className="meeting-hero__side">
          <div className="meeting-countdown">
            <span>starts in</span>
            <strong>04:48</strong>
            <small>hours · minutes</small>
          </div>
          <div className="meeting-people">
            <span>In the room</span>
            <AvatarStack names={today.attendees} max={5} size="md" />
            <small>{today.attendees.length} participants · Junior takes minutes</small>
          </div>
          <div className="meeting-room-status">
            <span>
              <Mic size={13} /> Recording + transcript
            </span>
            <StatusChip tone="success" dot>
              consent on
            </StatusChip>
          </div>
        </aside>
      </section>

      <section className="meeting-metrics">
        <div>
          <span>Decisions captured</span>
          <strong>18</strong>
          <small>this quarter</small>
        </div>
        <div>
          <span>Actions with owners</span>
          <strong>92%</strong>
          <small className="trend-good">+11 pts</small>
        </div>
        <div>
          <span>Avg. meeting length</span>
          <strong>38m</strong>
          <small className="trend-good">−9m</small>
        </div>
        <div>
          <span>Follow-ups closed</span>
          <strong>84%</strong>
          <small>within the week</small>
        </div>
      </section>

      <div className="meetings-layout">
        <div className="meetings-main">
          <section className="card">
            <header className="card__header">
              <div>
                <p className="eyebrow">Next</p>
                <h2 className="card__title">Upcoming rooms</h2>
              </div>
              <span className="count-badge">{upcoming.length}</span>
            </header>
            <div className="upcoming-list">
              {upcoming.map((meeting) => (
                <div className="upcoming-row" key={meeting.id}>
                  <span className="upcoming-row__date">
                    <strong>{meeting.when.replace('Thu ', '')}</strong>
                    <small>DEC</small>
                  </span>
                  <div className="upcoming-row__copy">
                    <strong>{meeting.title}</strong>
                    <small>
                      {meeting.when} · {meeting.time} · {meeting.duration}
                    </small>
                    <span>{meeting.agenda.join(' · ')}</span>
                  </div>
                  <AvatarStack names={meeting.attendees} max={4} />
                  <button className="icon-link" aria-label={`Open ${meeting.title}`} onClick={() => notify('Meeting workspace opened.')}>
                    <ChevronRight size={16} />
                  </button>
                </div>
              ))}
            </div>
            <footer className="card__footer">
              <span>Junior joins as a participant, not a fly on the wall.</span>
              <button className="text-link" onClick={() => notify('Meeting preferences opened.')}>
                Meeting rules <ArrowRight size={14} />
              </button>
            </footer>
          </section>

          <section className="card">
            <header className="card__header">
              <div>
                <p className="eyebrow">Minutes & decisions</p>
                <h2 className="card__title">The record</h2>
              </div>
              <StatusChip tone="success" dot>
                auto-captured
              </StatusChip>
            </header>
            <div className="past-list">
              {past.map((meeting) => (
                <button className="past-row" key={meeting.id} onClick={() => setSelected(meeting)}>
                  <span className="past-row__date">
                    <CalendarDays size={16} />
                    <span>{meeting.when}</span>
                  </span>
                  <span className="past-row__copy">
                    <strong>{meeting.title}</strong>
                    <small>
                      {meeting.decisions?.length} decisions · {meeting.actions?.length} action items ·{' '}
                      {meeting.duration}
                    </small>
                  </span>
                  <span className="past-row__people">
                    <Users size={13} /> {meeting.attendees.length}
                  </span>
                  <span className="past-row__cta">
                    View minutes <ChevronRight size={14} />
                  </span>
                </button>
              ))}
            </div>
            <footer className="card__footer">
              <span>Minutes are linked to the decisions, tasks and evidence they created.</span>
              <button className="text-link" onClick={() => notify('Decision ledger opened.')}>
                Decision ledger <ArrowRight size={14} />
              </button>
            </footer>
          </section>
        </div>

        <aside className="meetings-side">
          <section className="prep-card">
            <header className="prep-card__head">
              <span className="prep-card__eye">
                <Sparkles size={15} />
              </span>
              <div>
                <span>JUNIOR PREPARED</span>
                <small>Updated 09:38</small>
              </div>
            </header>
            <h3>Your 3-minute brief</h3>
            <div className="prep-list">
              <div>
                <span>01</span>
                <p>
                  <strong>Value is ahead.</strong> €2.4M annualised, 4.2× ROI. Open with Signal and Atlas,
                  not the cost story.
                </p>
              </div>
              <div>
                <span>02</span>
                <p>
                  <strong>One decision gates the quarter.</strong> Helix needs a 90-day Salesforce
                  exception; evidence is complete.
                </p>
              </div>
              <div>
                <span>03</span>
                <p>
                  <strong>Hold the line on Atlas.</strong> Defer billing, protect 12 December. Bring the
                  €22k bridge as the cost.
                </p>
              </div>
            </div>
            <button className="prep-card__button" onClick={() => openWithPrompt('Open my Q4 steering brief')}>
              Open full brief <ArrowRight size={14} />
            </button>
          </section>

          <section className="card followup-card">
            <header className="card__header">
              <div>
                <p className="eyebrow">Carried forward</p>
                <h2 className="card__title">Open follow-ups</h2>
              </div>
              <span className="count-badge">3</span>
            </header>
            <div className="followup-list">
              {[
                { title: 'Field-level redaction in connector manifest', owner: 'Daniel Okafor', due: '1 Dec' },
                { title: 'Helix exception evidence pack', owner: 'Priya Raman', due: 'Today' },
                { title: 'Atlas billing bridge costed', owner: 'Finance', due: 'Done' },
              ].map((item) => (
                <div className="followup-row" key={item.title}>
                  <span className={`followup-row__check ${item.due === 'Done' ? 'is-done' : ''}`}>
                    <Check size={11} />
                  </span>
                  <span>
                    <strong>{item.title}</strong>
                    <small>
                      {item.owner} · {item.due}
                    </small>
                  </span>
                </div>
              ))}
            </div>
            <footer className="card__footer">
              <span className="muted">Every action has one owner and a date.</span>
            </footer>
          </section>
        </aside>
      </div>

      <div className="page-footnote">
        <Clock3 size={14} />
        <span>
          Meetings and minutes are mocked. The production flow supports live calls, transcript, recording,
          decisions and task creation with human consent.
        </span>
        <span className="page-footnote__right">
          <ListChecks size={13} /> 18 decisions this quarter
        </span>
      </div>

      <Modal
        open={Boolean(selected)}
        onClose={() => setSelected(null)}
        eyebrow={selected ? `${selected.when} · ${selected.time} · ${selected.duration}` : undefined}
        title={selected?.title ?? ''}
        size="lg"
        footer={
          selected && (
            <>
              <button className="button button--ghost" onClick={() => setSelected(null)}>
                Close
              </button>
              <button
                className="button button--ghost"
                onClick={() => notify('Transcript and recording opened.')}
              >
                <FileText size={15} /> Transcript
              </button>
              <button
                className="button button--dark"
                onClick={() => {
                  notify('Action items routed to the delivery board with owners and dates.')
                  setSelected(null)
                }}
              >
                <ListChecks size={15} /> Create follow-ups
              </button>
            </>
          )
        }
      >
        {selected && (
          <div className="minutes">
            <div className="minutes__attendees">
              <span>Attendees</span>
              <AvatarStack names={selected.attendees} max={5} />
              <small>{selected.attendees.length} people + Junior</small>
            </div>
            <h3 className="detail-heading">Summary</h3>
            <p className="minutes__summary">{selected.summary}</p>
            <div className="minutes__columns">
              <section>
                <h3 className="detail-heading">Decisions</h3>
                <div className="decision-list">
                  {selected.decisions?.map((decision) => (
                    <div className="minutes__decision" key={decision}>
                      <Check size={13} />
                      <span>{decision}</span>
                    </div>
                  ))}
                </div>
              </section>
              <section>
                <h3 className="detail-heading">Actions</h3>
                <div className="minutes__actions">
                  {selected.actions?.map((action) => (
                    <div className="minutes__action" key={action.title}>
                      <span>{action.title}</span>
                      <small>
                        {action.owner} · {action.due}
                      </small>
                    </div>
                  ))}
                </div>
              </section>
            </div>
            <div className="minutes__foot">
              <Avatar name="Junior" kind="junior" size="sm" />
              <span>
                Minutes captured by Junior · <strong>linked evidence</strong> on Helix connector and Atlas
                scope options.
              </span>
              <button className="text-link" onClick={() => { setSelected(null); navigate('/governance') }}>
                Open evidence <ArrowRight size={13} />
              </button>
            </div>
          </div>
        )}
      </Modal>
    </>
  )
}
