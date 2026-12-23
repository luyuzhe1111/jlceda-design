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
  const args = {project: 'p', document: 'd', kind, docType: kind === 'sch' ? 1 : 3}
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
