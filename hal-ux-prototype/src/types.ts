export type RoleId = 'executive' | 'department' | 'it' | 'developer'

export type Status = 'on-track' | 'at-risk' | 'blocked' | 'discovery' | 'planned' | 'live'

export type GateStatus = 'passed' | 'pending' | 'blocked' | 'warning'

export interface Role {
  id: RoleId
  name: string
  short: string
  route: string
  description: string
  icon: string
}

export interface Kpi {
  id: string
  label: string
  value: string
  unit?: string
  delta: string
  direction: 'up' | 'down' | 'flat'
  detail: string
  series: number[]
  tone?: 'positive' | 'attention' | 'neutral'
}

export interface Decision {
  id: string
  title: string
  context: string
  owner: string
  due: string
  impact: string
  risk: 'low' | 'medium' | 'high'
  type: 'policy' | 'scope' | 'release' | 'budget'
  evidence: string[]
  status: 'open' | 'approved' | 'deferred'
}

export interface Incident {
  id: string
  title: string
  severity: 'SEV-1' | 'SEV-2' | 'SEV-3'
  status: 'Mitigating' | 'Monitoring' | 'Resolved'
  started: string
  impact: string
  owner: string
  service: string
}

export interface Meeting {
  id: string
  title: string
  when: string
  time: string
  duration: string
  attendees: string[]
  agenda: string[]
  status: 'today' | 'upcoming' | 'past'
  decisions?: string[]
  actions?: { title: string; owner: string; due: string }[]
  summary?: string
}

export type DepartmentId = 'cx' | 'ops' | 'fin' | 'rev' | 'people'

export interface Department {
  id: DepartmentId
  name: string
  short: string
  lead: string
  people: number
  color: string
  initiatives: number
  velocity: number
  budgetUsed: number
}

export interface Initiative {
  id: string
  code: string
  name: string
  description: string
  department: DepartmentId
  owner: string
  status: Status
  progress: number
  startQ: number
  endQ: number
  value: number
  investment: number
  roi: string
  gate: string
  gateStatus: GateStatus
  nextMilestone: string
  due: string
  risks: string[]
  workstreams: { name: string; progress: number; owner: string }[]
}

export interface Ticket {
  id: string
  title: string
  type: 'feature' | 'connector' | 'fix' | 'access' | 'experiment'
  department: DepartmentId
  initiative: string
  stage: 'intake' | 'build' | 'verify' | 'release' | 'live'
  priority: 'P1' | 'P2' | 'P3'
  owner: string
  assignees: string[]
  updated: string
  due: string
  gate: GateStatus
  gateLabel: string
  acceptance: string[]
  evidence: string[]
  activity: { time: string; text: string; actor: string }[]
}

export interface Policy {
  id: string
  name: string
  version: string
  owner: string
  scope: string
  enforcement: 'Automated' | 'Manual approval' | 'Advisory'
  coverage: number
  status: 'enforced' | 'exception' | 'draft'
}

export interface Finding {
  id: string
  title: string
  path: string
  severity: 'critical' | 'high' | 'medium' | 'low'
  verdict: 'BLOCK' | 'WARN' | 'ALLOW'
  guardian: string
  at: string
  remediation: string
}

export interface AuditEntry {
  id: string
  time: string
  actor: string
  action: string
  target: string
  gate: 'Policy' | 'Guardian' | 'CISO' | 'Human' | 'System'
  hash: string
}

export interface Service {
  name: string
  domain: string
  status: 'healthy' | 'degraded' | 'maintenance'
  availability: string
  latency: string
  errorRate: string
  version: string
  owner: string
}

export interface Integration {
  name: string
  category: string
  status: 'connected' | 'attention' | 'available'
  detail: string
  glyph: string
}

export interface PipelineStage {
  name: string
  status: GateStatus
  detail: string
  duration: string
}

export interface Pipeline {
  id: string
  app: string
  version: string
  environment: string
  commit: string
  stages: PipelineStage[]
  state: 'running' | 'blocked' | 'ready' | 'passed'
  gate: string
}

export interface CostPoint {
  month: string
  value: number
  cost: number
}

export interface DepartmentDemand {
  department: string
  requests: number
  inFlight: number
  value: number
}

export interface AssistantMessage {
  id: string
  from: 'junior' | 'user'
  text: string
  time: string
  actions?: { label: string; kind: 'approve' | 'navigate' | 'explain'; route?: string }[]
}

export interface JuniorReply {
  text: string
  actions?: { label: string; kind: 'approve' | 'navigate' | 'explain'; route?: string }[]
}

export interface AppRequest {
  title: string
  department: string
  outcome: string
  systems: string[]
  dataClass: string
}

export interface CheckRun {
  name: string
  status: 'passed' | 'warning' | 'running'
  detail: string
  time: string
}

export interface CodeLine {
  n: number
  tokens: { text: string; kind?: 'kw' | 'fn' | 'str' | 'var' | 'comment' | 'type' | 'punct' }[]
  highlight?: boolean
}
