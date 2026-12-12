/** A part that has been ordered. It is only a claim by its source until it is received. */
export interface SupplierRef { request_id: string; revision: number }

export interface PartRequest extends WayBack, SupplierRef {
  state: 'requested' | 'confirmed' | 'received'; source_id: string; source_name: string; arrives_min: number
  /** Someone should chase this: the source has not answered in time, or the part should be here and is not. */
  chase: 'no_answer' | 'not_here' | null
  /** What the source said that the plan cannot absorb, while it waits for the service manager (spec 147). */
  said?: { why: 'new_time' | 'cannot_supply' | 'no_answer'; arrives_min: number | null; at_min: number } | null
}

/** When the part is needed, which other source could step in, and until when without changing the plan. */
export interface WayBack {
  /** When the job is due to start or resume. A part that arrives by then changes nothing. */
  needed_by_min: number
  /** The last moment to order the backup and still have it by then. Null: there was no such moment. */
  switch_by_min: number | null
  backup_name: string | null; backup_eta_min: number | null
}

export interface PartNeed {
  part_id: string; name: string; qty: number; on_hand_home: number; sourced_from: string | null; arrives_min: number | null
  request: PartRequest | null
  /** An open observation from a shortage report, including while a supplier request is unreceived. */
  reported_missing: boolean
  parts_review: boolean
  /** Why this job will not get the part from the shelf, if it will not. */
  shortfall: 'out_of_stock' | 'claimed_by_earlier_jobs' | 'reported_missing' | null
}

export type OrderStatus = 'done' | 'in_progress' | 'scheduled' | 'waiting_for_part' | 'unplanned'

export interface Order {
  id: string; customer: string; vehicle: string; description: string; minutes: number; skill: string
  release_min: number; vehicle_ready_min: number; promise_min: number; parts: PartNeed[]
  start_min: number | null; end_min: number | null; technician: string | null; bay: string | null
  /** Technician minutes to make the car movable part-way through the job. Null: it cannot be moved while apart. */
  roll_out_min: number | null; set_up_min: number
  status: OrderStatus; late: boolean; short_of_parts: boolean; parts_blocked: boolean
  /** When a person said the job started and was done (spec 139); null while nobody has. `over_min`: minutes a started job is past its planned end. */
  started_min: number | null; done_min: number | null; over_min: number
  /** Photos the job's technician took, oldest first (spec 140). The picture itself is asked for by its id. */
  photos: Photo[]
}

export interface Photo { id: string; at_min: number; by: string | null }

/** Extra pieces of a stalled job: work done before the stall, and the time its bay is blocked. */
export interface Segment { ro_id: string; kind: 'done' | 'hold'; start_min: number; end_min: number; technician: string | null; bay: string }

/** Nothing on its own, draw up plans, or also carry out what trades nothing off (spec 155 rule 1). */
export type Autonomy = 'off' | 'plan' | 'act'

export interface Day {
  store: { id: string; name: string }
  sister_stores: { id: string; name: string; shuttle_minutes: number }[]
  now_min: number; day_start_clock: string; horizon_min: number; plan_version: number
  /** Whether the shop's clock runs by itself, and how many shop minutes pass in a real one (spec 154). */
  clock?: { running: boolean; speed: number }
  /** How much StallBreaker does on its own (spec 155 rule 1). */
  autonomy?: Autonomy
  /** The service manager and the parts counter lead (spec 129). */
  staff: { id: string; name: string; role: 'manager' | 'parts' }[]
  /** `id` is the first name, which every sentence uses; `name` is the full name. */
  technicians: { id: string; name: string; skills: string[] }[]
  bays: { id: string; name: string; kind: string }[]
  orders: Order[]
  segments: Segment[]
  open_proposal_id: string | null
  summary: { orders: number; done: number; in_progress: number; waiting_for_part: number; scheduled: number; promises_at_risk: number; requests_to_chase: number; last_finish_min: number }
}

/** The names on the sign-in page: all that is sent before anyone is signed in (spec 138 rule 2). */
/** A shop of the group, as the sign-in page lists it (spec 144). */
export interface ShopInfo { id: string; name: string; technicians: number; bays: number; orders: number }

export interface People { store: Day['store']; staff: Day['staff']; technicians: { id: string; name: string }[] }

export interface Slot { start_min: number; end_min: number; technician: string; bay: string }

export interface SourceOption {
  id: string; name: string; kind: string; eta_min: number; cost: number
  on_hand: number | null; available: boolean; risk: number | null; risk_basis: string | null; safe: boolean
  /** What the day would look like if this source were used: a real re-plan, not an estimate. */
  outcome: SourceOutcome | null
  /** Why the engine did not choose this source. Null for the engine's own pick. */
  why_not: string | null
}

export interface SourceOutcome {
  missed_promises: number; late_minutes: number; jobs_moved: number; bay_blocked_min: number
  cost: number; arrives_min: number; proven_best: boolean; late_margin_min: number; late_margin_capped: boolean
}

interface WaitBaseline {
  source_id: string; source_name: string; arrives_min: number
  missed_promises: number; late_minutes: number; bay_blocked_min: number
}

export interface PlanOption extends WayBack {
  key: string; title: string; source_id: string; source_name: string; arrives_min: number; cost: number
  missed_promises: number; late_minutes: number; jobs_moved: number; bay_blocked_min: number
  proven_best: boolean; solve_seconds: number; stalled_job: Slot
  /** How late the part can be before another promise is lost, in 15-minute steps up to 4 hours. */
  late_margin_min: number; late_margin_capped: boolean
  /** Why this plan must be approved by a person. Empty when nothing is traded off. */
  needs_you: string[]
  /** What happens to a car already on the lift: it waits in its bay, or it is rolled out. Null if work had not started. */
  bay_decision: 'hold' | 'roll_out' | null; bay_note: string | null; rolled_out_until: number | null
  changes: { ro_id: string; description: string; before: Slot; after: Slot }[]
  late_orders: { ro_id: string; vehicle: string; description: string; promise_min: number; end_min: number; late_before: boolean }[]
  unresolved_parts?: { ro_id: string; part_id: string }[]
  assignments: Record<string, Slot>
  same_source_wait?: WaitBaseline
}

export interface Proposal {
  id: string; status: string; plan_version: number; retiming_hold?: boolean
  /** A part that is missing, or a part already on its way that will arrive at a new time. */
  kind: 'missing_part' | 'late_part'; old_arrives_min?: number; new_arrives_min?: number | null
  /** For a part on its way: why its source is being planned again, and which source it was. */
  why?: 'new_time' | 'cannot_supply' | 'no_answer'; old_source_id?: string; old_source_name?: string
  request?: SupplierRef
  ro_id: string; vehicle: string; description: string; promise_min: number
  part_id: string; part_name: string; qty: number; now_min: number; in_progress: boolean
  /** When somebody reported the part missing; null when the service manager planned ahead of any report (spec 147). */
  reported_min?: number | null
  forced_source: string | null; forced_bay: 'hold' | 'roll_out' | null; can_roll_out: boolean; engine_source_id: string; current: Slot; sources: SourceOption[]; options: PlanOption[]
  no_replan: WaitBaseline
}

export interface LogEntry {
  id: number; at_min: number; kind: string
  detail: Record<string, unknown> & {
    customer_messages?: { ro_id: string; text: string; written_by?: string }[]; reason?: string; reason_by?: string
    /** What the approved plan was compared with on its card (spec 137 rule 1). */
    late_minutes?: number
    if_nobody_replans?: { source: string; arrives_min: number; cost: number | null; missed_promises: number; late_minutes: number }
  }
  /** For an approved plan: who it had to reach, and whether it did (spec 125). */
  notices?: NoticeStatus[]
}

export interface PrecheckItem {
  ro_id: string; vehicle: string; description: string; start_min: number; promise_min: number
  part_id: string; part_name: string; qty: number; reason: 'out_of_stock' | 'claimed_by_earlier_jobs' | 'reported_missing'; already_started: boolean
  /** A safe source that can deliver before the job starts, if there is one. */
  fix: { source_id: string; source_name: string; arrives_min: number; cost: number; over_limit: boolean } | null
}

export interface Precheck {
  checked_at_min: number; jobs_checked: number; flagged: PrecheckItem[]
  fixable_without_replan: number; need_a_decision: number; fix_cost: number
  /** Fixes that cost more than the parts counter may spend on one part: the service manager orders those (spec 141). */
  over_limit: number; over_limit_cost: number; spend_limit: number
  /** Parts ordered today, by a plan or ahead, and what they cost. */
  ordered_today: number; spent_today: number
}

/** What a note was read as: a technician's report, or a source's reply about an ordered part. Nothing happens until a person confirms it. */
export interface NoteReading {
  kind: 'missing_part' | 'late_part' | 'confirmed' | 'received' | 'cannot_supply' | 'unclear'
  ro_id: string | null; part_id: string | null; arrives_min: number | null
  vehicle: string | null; description: string | null; part_name: string | null
  /** Whose job the reading is about. */
  technician: string | null
  /** Where the part was ordered from; null for a missing part. */
  source_name: string | null
  request: SupplierRef | null
  /** The exact words of the note the reading rests on. */
  quote: string | null; why_unclear: string | null
  /** 'rules', or 'model: <name>'. */
  read_by: string
  /** Set when a model was set up but its answer could not be used. */
  fell_back_because: string | null
  /** The words spoke to the app, carried a link or threatened someone: read by nobody and sent nowhere (spec 143). */
  refused?: boolean
}

export interface ReaderScore { dev: { right: number; of: number }; held_out: { right: number; of: number }; outside: { right: number; of: number } }

export interface IntakeInfo {
  reader: string; sends_notes_out: boolean; eval: Record<string, ReaderScore> | null
  /** Who the note is sent to when a model reads: 'Groq', 'OpenAI' or 'OpenRouter'. */
  provider: string | null
  /** Why a model that was set up is not reading (not scored, did not beat the rules, set-up problem). */
  model_off_because: string | null
  /** A vision model is set up, so the label in a photo can be read (spec 140). */
  reads_photos?: boolean
}

export type LateCheck =
  | { holds: true; starts_min: number; spare_min: number; arrives_min: number }
  | { holds: false; arrives_min: number; missed_promises: number; late_minutes: number; jobs_moved: number }

/** The three demo roles (spec 116). */
export type RoleId = 'technician' | 'manager' | 'parts'

/** One thing waiting on a role (spec 122). */
/** The four things a technician can say about a job with one tap (spec 145). */
export type FlagKind = 'help' | 'over' | 'more_work' | 'customer_ok'

export interface TodoItem {
  lead_minutes?: number | null
  kind: 'report' | 'decide' | 'reported' | 'redecide' | 'plan_ahead' | 'chase' | 'order_ahead' | 'confirm' | 'plan_changed' | 'tell_customer' | 'note' | 'cancel_order' | 'approve_spend' | 'flag' | 'move_up' | 'late_part' | 'with_manager' | 'review_shortage' | 'part_here' | 'restock' | 'waiting' | 'agent_did' | 'customer_reply' | 'customer_answer'
  ro_id: string | null; part_id: string | null; part_name: string | null; technician: string | null
  /** One sentence on what it is. */
  text: string
  proposal_id?: number; count?: number; cost?: number; start_min?: number
  /** Something StallBreaker did on its own that can still be undone (spec 155 rule 7), and when it did it. */
  action_id?: number; at_min?: number
  /** For what an approved plan asks of a person (spec 125): the notice, a short title, and who wrote a customer message. */
  notice_id?: number; title?: string; written_by?: string
  /** Which of the four one-tap items a flag is (spec 145). */
  what?: FlagKind
  /** For a job whose part came early (spec 146): when it would be ready, when it is ready now, where, and what else moves. */
  end_min?: number; was_end_min?: number; bay?: string; moves?: { ro_id: string; text: string }[]
  source_name?: string; arrives_min?: number | null; chase?: 'no_answer' | 'not_here' | null
  /** For a part whose source said something the plan cannot absorb (spec 147): what it said. */
  why?: 'new_time' | 'cannot_supply' | 'no_answer'
  /** Which order a parts item is about, so an answer cannot land on a newer order for the same part. */
  request?: SupplierRef
}

/** Where one stalled job is between the three roles: 1 report, 2 decide, 3 get the part, 4 back to work. */
export interface Journey {
  step: 1 | 2 | 3 | 4 | null; owner: RoleId | null; ro_id: string | null; part_id: string | null; part_name: string | null; says: string
  /** Whose job it is, when it is a technician's turn (spec 127 rule 5). */
  technician: string | null
  /** The part is here but the job's start is still ahead: when it starts (spec 151 rule 6). */
  starts_min?: number | null
}

export interface RolesNow {
  now_min: number; journey: Journey; todo: Record<RoleId, TodoItem[]>; later: TodoItem[]
  /** Technicians' notices of a changed plan that have not been seen yet, for the service manager. */
  unseen: TodoItem[]
}

/** What an approved plan asked of one person, and whether it happened (spec 125). */
export interface NoticeStatus { kind: 'plan_changed' | 'tell_customer' | 'note' | 'cancel_order' | 'flag' | 'part_here' | 'restock'; ro_id: string; who: string | null; done_min: number | null; closed_because: string | null }

/** Why a plan, and a draft message for each customer it makes late (spec 103). Written by a model or as fixed wording. */
export interface PlanWords {
  option: string; reason: string; reason_by: string
  messages: { ro_id: string; vehicle: string; text: string; written_by: string }[]
  /** Set when a model was set up and some piece of its text was not used. */
  fell_back_because: string | null
}

/** Which group a promise is in (spec 132 rule 3). */
export type PromiseState = 'on_time' | 'at_risk' | 'late'

/** One bay as it is right now (spec 132 rule 6). */
export interface BayNow {
  id: string; name: string; kind: string; state: 'working' | 'waiting_for_part' | 'free'
  ro_id: string | null; description: string | null; technician: string | null
  /** When the work ends, or when the part it waits for is due. Null: nothing is ordered yet. */
  until_min: number | null
  next: { ro_id: string; start_min: number } | null
}

/** The service manager's first page (spec 132). */
export interface Today {
  now_min: number
  promises: { total: number; on_time: number; at_risk: number; late: number }
  work: { done: number; in_progress: number; waiting_for_part: number; to_start: number }
  bays: BayNow[]
  parts_on_the_way: { ro_id: string; part_id: string; part_name: string; source_name: string; arrives_min: number; state: 'requested' | 'confirmed'; chase: 'no_answer' | 'not_here' | null }[]
  parts_spend: number
  /** The promises that are late or at risk, late first, each with why (spec 132 rule 9). */
  watch: { ro_id: string; customer: string; vehicle: string; description: string; promise_min: number; end_min: number | null; state: PromiseState; why: string; whose: string; over_min: number }[]
  due_next: { ro_id: string; customer: string; vehicle: string; description: string; promise_min: number; end_min: number | null; state: PromiseState }[]
  /** What today's approved plans saved against waiting for the part (spec 137). */
  replanning: Replanning
}

/** Today's approved plans, added up against waiting for the part each time (spec 137). */
export interface Replanning {
  /** Plans approved today, and how many of them have their comparison in the log. */
  plans: number; measured: number
  promises_kept: number; late_minutes_avoided: number; parts_spend: number; extra_spend: number
  each: { log_id: number; at_min: number; ro_id: string; part: string; source: string; cost: number; extra_cost: number
    promises_kept: number; late_minutes_avoided: number; waited_for: string; waited_until_min: number }[]
}

/** One customer with a car in today (spec 135). */
export interface CustomerRow {
  ro_id: string; customer: string; vehicle: string; description: string
  technician: string | null; bay: string | null; start_min: number | null
  promise_min: number
  /** When the plan has the car ready, and how many minutes after the promise that is (0 when on time). */
  ready_min: number | null; late_min: number
  /** On time in the plan, but a part it needs is not here, ordered or answered for (spec 147). */
  short_of_part: boolean
  car: 'ready' | 'in_bay' | 'waiting_for_part' | 'not_started' | 'not_planned'
  tell: 'to_tell' | 'told' | null
  message: { notice_id: number; text: string; written_by: string | null; drafted_min: number; told_min: number | null } | null
}
export interface Customers {
  now_min: number
  counts: { total: number; ready: number; waiting: number; late: number; to_tell: number; told: number }
  customers: CustomerRow[]
}

/** One stretch of a technician's work (spec 136). */
export interface TechBlock {
  ro_id: string; description: string; bay: string | null; start_min: number; end_min: number
  kind: 'done' | 'working' | 'waiting_for_part' | 'to_come'; late: boolean
  /** A started job past its planned end: the stretch runs to now (spec 139). */
  over: boolean
}
/** One technician's day (spec 136). */
export interface TechnicianRow {
  id: string; name: string; skills: string[]
  state: 'working' | 'waiting_for_part' | 'free'
  /** Null `until_min`: the part they wait for has not been ordered yet. */
  current: { ro_id: string; description: string; bay: string | null; until_min: number | null; over_min: number } | null
  next: { ro_id: string; description: string; bay: string | null; start_min: number } | null
  jobs_total: number; jobs_done: number; booked_min: number; free_min: number; late: number
  blocks: TechBlock[]
}
export interface Technicians {
  now_min: number; closes_min: number
  counts: { working: number; waiting_for_part: number; free: number }
  technicians: TechnicianRow[]
}

/** One part on the shelf, with who needs it today and who could lend one (spec 133). */
export interface StockPart {
  part_id: string; name: string; unit_cost: number; status: 'short' | 'on_order' | 'enough'
  /** When this part was last counted: the morning count, unless someone corrected it since (spec 141). */
  counted_min: number
  on_hand: number; needed: number; spare: number; short: number; on_order: number; next_arrival_min: number | null
  stores: { id: string; name: string; on_hand: number; can_lend: boolean; safe: boolean; risk: number | null; basis: string | null }[]
  jobs: { ro_id: string; qty: number; start_min: number | null; state: 'on_shelf' | 'short' | 'reported' | 'on_order' | 'received'; source_name: string | null; arrives_min: number | null }[]
}
export interface Stock { counted_min: number; now_min: number; parts: StockPart[] }

/** A job the shop does, for a new repair order (spec 142). */
export interface JobType { code: string; description: string; minutes: number; parts: { part_id: string; name: string; qty: number }[] }
/** When a job of one type could be ready, and with whom. The four places are null when there is none today. */
export interface OrderQuote {
  job_code: string; description: string; minutes: number
  start_min: number | null; ready_min: number | null; technician: string | null; technician_name: string | null; bay: string | null
  short: { part_id: string; name: string }[]; promise_min: number | null; late_min: number | null
}

/** One thing that happened today, as the person signed in is told it (spec 134). */
export interface FeedItem { id: string; at_min: number; kind: string; ro_id: string | null; text: string; page: 'today' | 'schedule' | 'activity' | 'jobs' | 'parts' | 'customers' }
/** `epoch` changes when the day is reset, so what was seen starts again. */
export interface Feed { epoch: number; items: FeedItem[] }
