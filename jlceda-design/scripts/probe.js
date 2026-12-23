// Async body for lceda-pro invoke. No changes, saving, repouring or session switching.
const { project, document: target, kind, docType } = __CLI__.args
if (!project || !target || !['sch', 'pcb', 'stack'].includes(kind) || docType == null) {
  throw Error('Missing target')
}
async function verifyTarget() {
  const p = await eda.dmt_Project.getCurrentProjectInfo()
  const d = await eda.dmt_SelectControl.getCurrentDocumentInfo()
  if (p?.uuid !== project || d?.parentProjectUuid !== project ||
      d?.uuid !== target || d?.documentType !== docType) {
    throw Error('Active project, document, or type changed')
  }
}
await verifyTarget()
const summary = { project, document: target, kind }
if (kind === 'stack') {
  if (typeof eda.pcb_Layer?.getStackup !== 'function') throw Error('Stackup API unavailable')
  const stackup = await eda.pcb_Layer.getStackup()
  await verifyTarget()
  if (!Array.isArray(stackup?.layers) || !stackup.layers.length) throw Error('Missing stackup')
  return {...summary, stackup}
}
if (kind === 'sch') {
  const ready = await eda.sch_Document.waitForAllDocsConsistent({timeoutMs: 30000})
  if (ready?.ok !== true) throw Error('Schematic consistency not established')
  await verifyTarget()
  summary.strictDrc = await eda.sch_Drc.check(true, false, false)
} else {
  const pcb = eda.pcb_Document
  if (await pcb.getCalculatingRatlineStatus() !== 'active') throw Error('Ratline calculation inactive')
  summary.strictDrc = await eda.pcb_Drc.check(true, false, false)
  const ids = new Set(), cursors = new Set(), sample = []
  let cursor, total
  for (;;) {
    const page = await pcb.getRatlines(cursor ? {cursor} : {})
    if (!Array.isArray(page?.items) || typeof page.hasMore !== 'boolean') throw Error('Invalid ratline page')
    if (page.total != null) {
      if (total != null && total !== page.total) throw Error('Ratline total changed')
      total = page.total
    }
    for (const item of page.items) {
      if (!item.primitiveId || ids.has(item.primitiveId)) throw Error('Missing or duplicate ratline ID')
      ids.add(item.primitiveId)
      if (sample.length < 3) sample.push([item.net, item.startId, item.endId])
    }
    if (!page.hasMore) break
    cursor = page.nextCursor
    if (!page.items.length || !cursor || cursors.has(cursor)) throw Error('Invalid ratline cursor')
    cursors.add(cursor)
  }
  if (total != null && total !== ids.size) throw Error('Incomplete ratline data')
  if (await pcb.getCalculatingRatlineStatus() !== 'active') throw Error('Ratline state changed')
  Object.assign(summary, {ratlines: ids.size, sample})
}
await verifyTarget()
if (typeof summary.strictDrc !== 'boolean') throw Error('Missing DRC result')
return summary
