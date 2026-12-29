'use strict'
const test = require('node:test')
const assert = require('node:assert/strict')
const { readFileSync } = require('node:fs')
const { join } = require('node:path')

const AsyncFunction = (async () => {}).constructor
const probe = new AsyncFunction('__CLI__', 'eda',
  readFileSync(join(__dirname, '../jlceda-design/scripts/probe.js'), 'utf8'))
const line = n => ({primitiveId: 'r' + n, net: 'N' + n, startId: 'a', endId: 'b'})
const page = (...ids) => ({items: ids.map(line), hasMore: false})
const more = (id, nextCursor) => ({...page(id), hasMore: true, nextCursor})

function fixture(kind, {pages = [page()], ready = true, drc = true, states = ['active', 'active']} = {}) {
  const args = {project: 'p', document: 'd', kind, docType: ['sch', 'enet'].includes(kind) ? 1 : 3}
  if (kind === 'enet') args.pcb = 'pcb'
  const doc = {uuid: 'd', parentProjectUuid: 'p', documentType: args.docType}
  const calls = []
  const eda = {
    dmt_Project: {getCurrentProjectInfo: () => ({uuid: 'p'})},
    dmt_SelectControl: {getCurrentDocumentInfo: () => ({...doc})},
    sch_Document: {waitForAllDocsConsistent: async () => {
      calls.push('wait')
      return {ok: ready}
    }},
    [kind + '_Drc']: {check: async (...flags) => {
      assert.deepEqual(flags, [true, false, false])
      calls.push('drc')
      return drc
    }},
    pcb_Document: {
      getCalculatingRatlineStatus: () => states.shift(),
      getRatlines: options => {
        calls.push(options)
        return pages.shift()
      }
    }
  }
  return {run: () => probe({args}, eda), doc, eda, calls}
}

test('Reject foreign project, document or type before checking', async () => {
  const pcb = fixture('pcb')
  pcb.eda.dmt_Project.getCurrentProjectInfo = () => ({uuid: 'other'})
  await assert.rejects(pcb.run(), /Active project/)
  assert.deepEqual(pcb.calls, [])
  for (const key of ['parentProjectUuid', 'uuid', 'documentType']) {
    const f = fixture('sch')
    f.doc[key] = 'other'
    await assert.rejects(f.run(), /Active project/)
    assert.deepEqual(f.calls, [])
  }
})

test('Wait for SCH consistency and preserve a failed DRC', async () => {
  const f = fixture('sch', {drc: false})
  assert.equal((await f.run()).strictDrc, false)
  assert.deepEqual(f.calls, ['wait', 'drc'])
  const pending = fixture('sch', {ready: false})
  await assert.rejects(pending.run(), /consistency/)
  assert.deepEqual(pending.calls, ['wait'])
  await assert.rejects(fixture('sch', {drc: null}).run(), /Missing DRC/)
})

test('Follow PCB cursors, count every ID, return up to three samples', async () => {
  const f = fixture('pcb', {pages: [{...more(1, 'next'), total: 4}, page(2, 3, 4)]})
  assert.deepEqual(await f.run(), {
    project: 'p', document: 'd', kind: 'pcb', strictDrc: true, ratlines: 4,
    sample: [['N1', 'a', 'b'], ['N2', 'a', 'b'], ['N3', 'a', 'b']]
  })
  assert.deepEqual(f.calls, ['drc', {}, {cursor: 'next'}])
  const empty = await fixture('pcb', {drc: false}).run()
  assert.equal(empty.ratlines, 0)
  assert.equal(empty.strictDrc, false)
})

for (const [name, options, error] of [
  ['disabled', {states: ['inactive']}, /inactive/],
  ['disabled after read', {states: ['active', 'inactive']}, /state changed/],
  ['missing cursor', {pages: [more(1)]}, /cursor/],
  ['cursor loop', {pages: [more(1, 'x'), more(2, 'x')]}, /cursor/],
  ['repeated ID', {pages: [more(1, 'x'), page(1)]}, /duplicate/],
  ['missing total entries', {pages: [{...page(1), total: 2}]}, /Incomplete/],
  ['changing total', {pages: [{...more(1, 'x'), total: 3}, {...page(2), total: 2}]}, /total changed/],
  ['missing hasMore', {pages: [{items: []}]}, /Invalid ratline page/]
]) {
  test('Reject PCB ratline data when ' + name, async () => {
    await assert.rejects(fixture('pcb', options).run(), error)
  })
}

test('Reject a switch while waiting for SCH or reading PCB', async () => {
  const sch = fixture('sch')
  sch.eda.sch_Document.waitForAllDocsConsistent = () => {
    sch.doc.uuid = 'other'
    return {ok: true}
  }
  await assert.rejects(sch.run(), /Active project/)
  assert.deepEqual(sch.calls, [])
  const pcb = fixture('pcb')
  pcb.eda.pcb_Document.getRatlines = () => {
    pcb.doc.uuid = 'other'
    return page()
  }
  await assert.rejects(pcb.run(), /Active project/)
})

test('Return the physical stack without DRC or ratline calls', async () => {
  const f = fixture('stack')
  const stackup = {layers: [{kind: 'copper'}], unit: 'mm'}
  f.eda.pcb_Layer = {getStackup: async () => stackup}
  assert.deepEqual(await f.run(), {project: 'p', document: 'd', kind: 'stack', stackup})
  assert.deepEqual(f.calls, [])
})

test('Reject a missing stackup API, empty layers or a switched board', async () => {
  const f = fixture('stack')
  await assert.rejects(f.run(), /API unavailable/)
  f.eda.pcb_Layer = {getStackup: async () => ({layers: []})}
  await assert.rejects(f.run(), /Missing stackup/)
  f.eda.pcb_Layer.getStackup = async () => {
    f.doc.uuid = 'other'
    return {layers: [{}]}
  }
  await assert.rejects(f.run(), /Active project/)
})

function padFixture() {
  const f = fixture('pads')
  const c = (id, ref, nets) => ({
    getState_PrimitiveId: () => id,
    getState_Designator: () => ref,
    getState_Pads: () => nets.map((net, i) => ({primitiveId: id + i, padNumber: '01', net}))
  })
  const items = [c('b', 'U1', ['VCC']), c('a', 'J1', ['GND', 'GND'])]
  let flip = false
  const api = {
    getAll: async () => (flip = !flip) ? items : items.slice().reverse(),
    getAllPrimitiveId: async () => ['b', 'a']
  }
  f.eda.pcb_PrimitiveComponent = api
  return {...f, api, items}
}

test('Read PCB component pads twice, retaining repeated numbers without DRC', async () => {
  const f = padFixture()
  const r = await f.run()
  assert.equal(r.kind, 'pads')
  assert.equal(r.padCount, 3)
  assert.equal(r.version, 1)
  assert.deepEqual(r.components[0], {id: 'a', ref: 'J1', pads: [
    {id: 'a0', pin: '01', net: 'GND'}, {id: 'a1', pin: '01', net: 'GND'}
  ]})
  assert.deepEqual(f.calls, [])
})

test('Reject pad snapshot on a foreign board or incomplete component inventory', async () => {
  for (const ids of [['b'], ['a', 'a'], ['b', 'c'], ['a', 'b', 'c']]) {
    const f = padFixture()
    f.api.getAllPrimitiveId = async () => ids
    await assert.rejects(f.run(), /inventory/)
  }
  const f = padFixture()
  f.api.getAll = async () => {
    f.doc.uuid = 'other'
    return f.items
  }
  await assert.rejects(f.run(), /Active project/)
})

test('Reject a short read or net change between PCB snapshots', async () => {
  const f = padFixture()
  f.items[0].getState_Pads = () => []
  await assert.rejects(f.run(), /pad data/)
  const g = padFixture()
  g.api.getAllPrimitiveId = async () => {
    g.items[0].getState_Pads = () => [{primitiveId: 'b0', padNumber: '01', net: 'GND'}]
    return ['a', 'b']
  }
  await assert.rejects(g.run(), /pad data changed/)
})

function netFixture(ready = true) {
  const f = fixture('enet', {ready})
  const page = {uuid: 'd', parentSchematicUuid: 's'}
  const board = {parentProjectUuid: 'p', pcb: {uuid: 'pcb', parentProjectUuid: 'p'},
    schematic: {uuid: 's', parentProjectUuid: 'p', page: [page]}}
  f.eda.dmt_Project.waitForReady = async (project, ms) => {
    assert.equal(project, 'p')
    assert.equal(ms, 10000)
    return true
  }
  f.eda.dmt_Board = {getCurrentBoardInfo: async () => board}
  f.eda.sch_ManufactureData = {getNetlistFile: async (name, type) => {
    f.calls.push([name, type])
    return {text: async () => '{"components":{}}'}
  }}
  return {...f, board}
}

test('Wait before getting the JLCEDA file and verify the associated board', async () => {
  const f = netFixture()
  const out = await f.run()
  assert.deepEqual(f.calls, ['wait', ['handoff', 'JLCEDA']])
  assert.deepEqual(out, {kind: 'enet', project: 'p', document: 'd', schematic: 's',
    pcb: 'pcb', netlist: '{"components":{}}'})
})

test('Refuse export on a different board, missing page, stale tree or unsettled canvas', async () => {
  for (const mutate of [
    f => {f.board.pcb.uuid = 'other'},
    f => {f.board.pcb.parentProjectUuid = 'other'},
    f => {f.board.schematic.page = []},
    f => {f.board.schematic.page[0].parentSchematicUuid = 'other'},
    f => {f.board.schematic = null},
    f => {f.eda.dmt_Project.waitForReady = async () => false}
  ]) {
    const f = netFixture()
    mutate(f)
    await assert.rejects(f.run(), /mismatch|tree/)
    assert.deepEqual(f.calls, [])
  }
  const f = netFixture(false)
  await assert.rejects(f.run(), /consistency/)
  assert.deepEqual(f.calls, ['wait'])
})

test('Reject netlist exports if focus or board binding changes while reading the file', async () => {
  for (const mutate of [
    f => {f.doc.uuid = 'other'},
    f => {f.board.pcb.uuid = 'other'},
    f => {f.board.schematic.uuid = f.board.schematic.page[0].parentSchematicUuid = 'another'}
  ]) {
    const f = netFixture()
    f.eda.sch_ManufactureData.getNetlistFile = async () => ({text: async () => {
      mutate(f)
      return '{}'
    }})
    await assert.rejects(f.run(), /mismatch|changed/)
  }
  for (const file of [undefined, {}, {text: async () => ' '}]) {
    const f = netFixture()
    f.eda.sch_ManufactureData.getNetlistFile = async () => file
    await assert.rejects(f.run(), /netlist/)
  }
})
