export const meta = { name: 'run-stage', description: 'Build, check and merge the tasks of one stage in parallel' }

const MAX_FIXES = 2
const { tasks, helper, goalBranch, slots } = args
const text = { type: 'string' }
const BUILT = { type: 'object', required: ['branch', 'sha', 'summary'], properties: { branch: text, sha: text, summary: text } }
const CHECKED = { type: 'object', required: ['verdict', 'findings'], properties: { verdict: { enum: ['pass', 'fail'] }, findings: text } }
const CLOSED = { type: 'object', required: ['result', 'detail'], properties: { result: { enum: ['merged', 'conflict', 'tests_failed', 'not_done', 'error'] }, detail: text } }

let active = 0
const waiting = []
async function withSlot(fn) {
  if (active >= slots) await new Promise(resolve => waiting.push(resolve))
  else active++
  try { return await fn() } finally {
    const next = waiting.shift()
    if (next) next()
    else active--
  }
}

let tail = Promise.resolve()
function oneAtATime(fn) {
  const run = tail.then(fn)
  tail = run.catch(() => null)
  return run
}

async function ask(prompt, opts) {
  try { return await agent(prompt, opts) } catch (e) { log(`${opts.label}: ${e.message}`); return null }
}

const closer = (label, command) => oneAtATime(async () => {
  const opts = { label, agentType: 'aok:closer', schema: CLOSED }
  const prompt = `Run exactly this command in the main checkout and return its JSON:\n${command}`
  return (await ask(prompt, opts)) ?? (await ask(prompt, { ...opts, label: `${label} again` })) ?? { result: 'error', detail: 'the closing step gave no result' }
})

async function giveUp(task, reason) {
  await closer(`give up ${task.id}`, `${helper} give-up ${task.id} --reason ${JSON.stringify(reason.slice(0, 300)).replace(/[`$]/g, '')}`)
  return { id: task.id, merged: false, reason }
}

async function work(task) {
  let previous = task.checked ?? null
  let findings = null
  let checked = Boolean(task.checked)
  for (let attempt = 0; attempt <= MAX_FIXES; attempt++) {
    if (!checked) {
      const built = await ask(
        `Task:\n${JSON.stringify(task)}\nGoal branch: ${goalBranch}\n` + (previous ? `Earlier work: commit ${previous.sha}. Merge it into your branch first.\n` : '') + (findings ? `Fix these findings:\n${findings}\n` : ''),
        { label: `build ${task.id} #${attempt + 1}`, agentType: 'aok:builder', isolation: 'worktree', schema: BUILT })
      if (!built) { findings = findings ?? 'The last builder ended without a result.'; continue }
      previous = { sha: built.sha }
      const check = await ask(
        `Task:\n${JSON.stringify(task)}\nCommit to check: ${built.sha}\nFirst run: ${helper} check ${task.id} ${built.sha}`,
        { label: `check ${task.id} #${attempt + 1}`, agentType: 'aok:checker', isolation: 'worktree', schema: CHECKED })
      if (check?.verdict !== 'pass') {
        findings = check ? check.findings.trim() || 'The check failed without findings.' : 'The check gave no result.'
        continue
      }
    }
    const closed = await closer(`merge ${task.id}`, `${helper} close ${task.id} ${previous.sha}`)
    if (closed.result === 'merged') return { id: task.id, merged: true }
    findings = `${closed.result}: ${closed.detail}`
    checked = false
  }
  return giveUp(task, findings)
}

const known = new Set(tasks.map(t => t.id))
const runs = new Map()
function start(task) {
  if (!runs.has(task.id)) {
    runs.set(task.id, (async () => {
      const needed = await Promise.all(task.depends_on.filter(id => known.has(id)).map(id => start(tasks.find(t => t.id === id))))
      const missing = needed.find(r => !r.merged)
      return missing ? giveUp(task, `needs ${missing.id}, which is not done`) : withSlot(() => work(task))
    })())
  }
  return runs.get(task.id)
}

const results = await Promise.all(tasks.map(start))
return { merged: results.filter(r => r.merged).map(r => r.id), not_done: results.filter(r => !r.merged) }
