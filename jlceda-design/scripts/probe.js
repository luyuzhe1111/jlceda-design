// Async body for lceda-pro invoke. No changes, saving, repouring or session switching.
const { project, document: target, kind, docType } = __CLI__.args
if (!project || !target || !['sch', 'pcb', 'stack', 'pads', 'enet'].includes(kind) || docType == null) {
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
if (kind === 'enet') {
  const {pcb} = __CLI__.args
  if (!pcb) throw Error('Missing paired PCB identity')
  if (await eda.dmt_Project.waitForReady(project, 10000) !== true) throw Error('Project tree not ready')
  async function pairedSchematic() {
    await verifyTarget()
    const board = await eda.dmt_Board.getCurrentBoardInfo()
    const sch = board?.schematic
    if (board?.parentProjectUuid !== project || board.pcb?.uuid !== pcb ||
        board.pcb.parentProjectUuid !== project || !sch?.uuid || sch.parentProjectUuid !== project ||
        !Array.isArray(sch.page) || !sch.page.some(p => p.uuid === target && p.parentSchematicUuid === sch.uuid)) {
      throw Error('Schematic page or paired PCB mismatch')
    }
    await verifyTarget()
    return sch.uuid
  }
  const schematic = await pairedSchematic()
  const ready = await eda.sch_Document.waitForAllDocsConsistent({timeoutMs: 30000})
  if (ready?.ok !== true) throw Error('Schematic consistency not established')
  if (await pairedSchematic() !== schematic) throw Error('Schematic changed before export')
  const file = await eda.sch_ManufactureData.getNetlistFile('handoff', 'JLCEDA')
  if (typeof file?.text !== 'function') throw Error('Missing JLCEDA netlist file')
  const netlist = await file.text()
  if (typeof netlist !== 'string' || !netlist.trim()) throw Error('Empty JLCEDA netlist')
  if (await pairedSchematic() !== schematic) throw Error('Schematic changed during export')
  return {...summary, schematic, pcb, netlist}
}
if (kind === 'pads') {
  const components = eda.pcb_PrimitiveComponent
  const byId = (a, b) => a.id < b.id ? -1 : a.id > b.id ? 1 : 0
  async function capture() {
    const items = await components.getAll()
    if (!Array.isArray(items) || !items.length) throw Error('Missing PCB components')
    const rows = items.map(item => {
      const id = item.getState_PrimitiveId(), ref = item.getState_Designator()
      const pads = item.getState_Pads()
      if (!id || !ref || !Array.isArray(pads) || !pads.length) {
        throw Error('Missing component identity or pad data for ' + (ref || id))
      }
      return {id, ref, pads: pads.map(p => ({
        id: p.primitiveId, pin: p.padNumber, net: p.net
      })).sort(byId)}
    }).sort(byId)
    await verifyTarget()
    return rows
  }
  const rows = await capture()
  const ids = await components.getAllPrimitiveId()
  if (!Array.isArray(ids) || new Set(ids).size !== rows.length || ids.length !== rows.length ||
      ids.slice().sort().some((id, i) => !id || id !== rows[i].id)) {
    throw Error('Component inventory mismatch')
  }
  await verifyTarget()
  const again = await capture()
  if (JSON.stringify(rows) !== JSON.stringify(again)) throw Error('PCB pad data changed')
  return {...summary, version: 1, components: rows, padCount: rows.reduce((n, c) => n + c.pads.length, 0)}
}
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
