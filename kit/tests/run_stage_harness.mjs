// Runs a workflow script with fake agents: node run_stage_harness.mjs <script> < {"args": ..., "replies": ...}
//
// `replies` has a list for "build a", "check a", "close a" or "give-up a". Each call takes the next entry:
// an answer, null (the agent ended without a result) or {"throws": "<message>"}. After that, all goes well.
// Prints {"result", "calls", "events", "logs"}. An event is "start <call number>" or "end <call number>".
import { readFileSync } from 'node:fs'

const { args, replies = {} } = JSON.parse(readFileSync(0, 'utf8'))
const calls = [], events = [], logs = []

const DURATION_MS = { build: 9, check: 5, close: 3, 'give-up': 1 }
const GOOD = {
  build: number => ({ branch: `branch-${number}`, sha: `sha${number}`, summary: 'done' }),
  check: () => ({ verdict: 'pass', findings: '' }),
  close: () => ({ result: 'merged', detail: 'merge commit x' }),
  'give-up': () => ({ result: 'not_done', detail: 'noted' }),
}

function whatFor(prompt, { agentType }) {
  if (agentType === 'aok:builder') return ['build', /"id":"([^"]+)"/.exec(prompt)[1]]
  const command = { 'aok:checker': / (check) (\S+) \S+$/m, 'aok:closer': / (close|give-up) (\S+) / }[agentType]
  return command.exec(prompt).slice(1, 3)
}

async function agent(prompt, opts) {
  const [kind, task] = whatFor(prompt, opts)
  const number = calls.push({ kind, task, prompt, opts }) - 1
  events.push(`start ${number}`)
  await new Promise(resolve => setTimeout(resolve, DURATION_MS[kind]))
  events.push(`end ${number}`)
  const planned = replies[`${kind} ${task}`] ?? []
  const reply = planned.length ? planned.shift() : GOOD[kind](number)
  if (reply?.throws) throw new Error(reply.throws)
  return reply
}

// What Claude Code does not give to a script.
const refuse = name => () => { throw new Error(`${name} is not there in a workflow script`) }
class FakeDate extends Date {
  constructor(...given) {
    if (!given.length) refuse('new Date()')()
    super(...given)
  }
  static now() { refuse('Date.now()')() }
}
const FakeMath = Object.create(Math, { random: { value: refuse('Math.random()') } })

const scope = {
  agent, args,
  log: message => { logs.push(message) },
  phase: () => {},
  parallel: thunks => Promise.all(thunks.map(thunk => thunk().catch(() => null))),
  pipeline: (items, ...stages) => Promise.all(items.map(async (item, index) => {
    let value = item
    try { for (const stage of stages) value = await stage(value, item, index) } catch { return null }
    return value
  })),
  Date: FakeDate, Math: FakeMath, process: undefined, fetch: undefined, setTimeout: undefined,
}
const AsyncFunction = (async () => {}).constructor
const body = readFileSync(process.argv[2], 'utf8').replace(/^export const meta/, 'const meta')
const result = await new AsyncFunction(...Object.keys(scope), body)(...Object.values(scope))
console.log(JSON.stringify({ result, calls, events, logs }))
