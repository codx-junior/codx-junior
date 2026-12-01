import type { AppRequest, JuniorReply } from '../types'

/**
 * Mock API — the prototype has no backend. Every method below resolves locally
 * with a small simulated latency so loading and interaction states are real.
 */

const delay = (ms: number) => new Promise<void>((resolve) => window.setTimeout(resolve, ms))

export async function sendJuniorMessage(text: string): Promise<JuniorReply> {
  await delay(850 + Math.random() * 500)
  const q = text.toLowerCase()

  if (q.includes('leak') || q.includes('cost') || q.includes('budget') || q.includes('spend')) {
    return {
      text: 'Run-rate is **€23.6k/month**, €4.4k under the €28k envelope. Three things account for the variance:\n\n• **Helix retries** are consuming 18% more tokens while the partner incident is open.\n• **Atlas design reviews** were consolidated, saving ~€2.1k this month.\n• **Ledger discovery** is running in a capped sandbox, so no production spend yet.\n\nI would move €3k of the unused envelope to Helix QA until the incident closes, then return it to the central pool.',
      actions: [
        { label: 'Open cost detail', kind: 'navigate', route: '/' },
        { label: 'Approve the reallocation', kind: 'approve' },
      ],
    }
  }

  if (q.includes('helix') || q.includes('blocked')) {
    return {
      text: 'Helix is blocked by one control, not by delivery. The Salesforce connector needs an approved **data-sharing exception** for two governed objects in EU production.\n\nThe evidence bundle is complete: data-flow map, field-level redaction test and a 90-day expiry. The release is otherwise green — 24 connector tests, 6 integration checks and a signed QA report.\n\n**Waiting costs roughly €78k of value per week.** I recommend a time-boxed approval with the redaction condition attached.',
      actions: [
        { label: 'Review the exception', kind: 'approve' },
        { label: 'Show Helix evidence', kind: 'navigate', route: '/governance' },
      ],
    }
  }

  if (q.includes('atlas') || q.includes('scope') || q.includes('defer')) {
    return {
      text: 'Atlas can launch on **12 December** without the billing migration. Deferring it removes four dependencies and eight days of critical-path work.\n\nThe trade-off: billing lands in Q1 and finance carries a manual bridge for six weeks. That bridge is costed at **€22k** — less than the launch delay risk.\n\nI have prepared both options for the 14:30 steering. My recommendation is **Option B: defer billing, protect the date**.',
      actions: [{ label: 'Open the options', kind: 'navigate' }],
    }
  }

  if (q.includes('board') || q.includes('brief') || q.includes('narrative') || q.includes('meeting')) {
    return {
      text: 'Here is the board narrative I would use:\n\n**1. Value is compounding.** €2.4M annualised, 4.2× portfolio ROI, 94% of releases passing all gates first time.\n\n**2. The portfolio is more focused.** Atlas and Helix carry 71% of Q4 value; we removed three low-value requests at intake.\n\n**3. Cost is under control.** AI run-rate is 16% below plan and cost per governed release is down 11%.\n\n**4. The ask.** Approve the Helix exception and the Atlas scope decision today so both commitments hold. I can turn this into the board pack before Thursday.',
      actions: [{ label: 'Draft the board pack', kind: 'approve' }],
    }
  }

  if (q.includes('roi') || q.includes('value') || q.includes('kpi')) {
    return {
      text: 'Portfolio ROI is **4.2×** on a €2.4M annualised value base. The strongest contributors are Signal (6.4×) and Atlas (4.1×); Helix is modelled at 3.5× once the connector is certified.\n\nThe number I would watch is **value at risk**, not ROI. €640k of Q4 value is currently waiting on one executive decision. Everything else is inside tolerance.',
      actions: [{ label: 'Open value model', kind: 'navigate' }],
    }
  }

  if (q.includes('incident') || q.includes('risk') || q.includes('security')) {
    return {
      text: 'Two incidents are open. **INC-318** is a SEV-2 on the Helix partner API — latency is up 3.2× and three enterprise accounts are degraded. Rollback is ready if the 16:00 fix is not clean.\n\n**INC-314** is a SEV-3 SSO loop affecting 0.8% of Atlas sessions; a workaround is live and the fix is in the current build.\n\nNo critical governance findings. One high finding is blocking the Helix release, which is exactly the gate doing its job.',
      actions: [{ label: 'Open incident room', kind: 'navigate' }],
    }
  }

  if (q.includes('hello') || q.includes('hi') || q.includes('good morning')) {
    return {
      text: 'Good morning. I have the portfolio, the governance queue and the delivery floor in front of me. We have **three decisions due** and **one release blocked** on a policy exception.\n\nWhere would you like to start?',
    }
  }

  return {
    text: 'I have that context. The short answer: the portfolio is healthy, but **one decision is concentrating risk**. Helix is waiting on a scoped Salesforce exception that protects €640k of Q4 value, and Atlas needs a scope decision before Wednesday.\n\nI can prepare the evidence, model the trade-offs, or take you straight to the decision. What would be most useful?',
    actions: [
      { label: 'Show what needs a decision', kind: 'approve' },
      { label: 'Brief me in 30 seconds', kind: 'explain' },
    ],
  }
}

export async function approveDecision(id: string): Promise<{ id: string; status: 'approved' }> {
  await delay(550)
  return { id, status: 'approved' }
}

export async function submitAppRequest(request: AppRequest): Promise<{ id: string; route: string }> {
  await delay(900)
  return {
    id: `REQ-${Math.floor(260 + Math.random() * 50)}`,
    route: `${request.department} intake → architecture review → sandbox`,
  }
}

export async function runPipeline(id: string): Promise<{ id: string; status: 'queued' }> {
  await delay(500)
  return { id, status: 'queued' }
}
