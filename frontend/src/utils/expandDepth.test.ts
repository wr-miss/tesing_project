import { describe, expect, it } from 'vitest'
import { buildCollapsedMap } from './expandDepth'
import type { RequirementTree } from '../types'

const sampleTree = {
  scenes: [
    {
      id: 1,
      checkpoints: [{ id: 10 }, { id: 11 }],
    },
    {
      id: 2,
      checkpoints: [{ id: 20 }],
    },
  ],
} as unknown as RequirementTree

describe('buildCollapsedMap', () => {
  it('returns empty map when tree is null or undefined', () => {
    expect(buildCollapsedMap(null, 'all')).toEqual({})
    expect(buildCollapsedMap(undefined, 'none')).toEqual({})
  })

  it('folds both scenes and checkpoints when depth is none', () => {
    expect(buildCollapsedMap(sampleTree, 'none')).toEqual({
      's-1': true,
      'cp-10': true,
      'cp-11': true,
      's-2': true,
      'cp-20': true,
    })
  })

  it('expands scenes and folds checkpoints when depth is checkpoint', () => {
    expect(buildCollapsedMap(sampleTree, 'checkpoint')).toEqual({
      's-1': false,
      'cp-10': true,
      'cp-11': true,
      's-2': false,
      'cp-20': true,
    })
  })

  it('expands both scenes and checkpoints when depth is all', () => {
    expect(buildCollapsedMap(sampleTree, 'all')).toEqual({
      's-1': false,
      'cp-10': false,
      'cp-11': false,
      's-2': false,
      'cp-20': false,
    })
  })
})
