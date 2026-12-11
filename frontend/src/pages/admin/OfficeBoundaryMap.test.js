import { describe, expect, it } from 'vitest'
import { rectangleCorners } from './OfficeBoundaryMap'

describe('rectangle boundary coordinates', () => {
  it('creates four corners regardless of drag direction', () => {
    expect(rectangleCorners({ lat: 18.5, lng: 73.8 }, { lat: 18.6, lng: 73.9 })).toEqual([
      [18.6, 73.8],
      [18.6, 73.9],
      [18.5, 73.9],
      [18.5, 73.8],
    ])
    expect(rectangleCorners({ lat: 18.6, lng: 73.9 }, { lat: 18.5, lng: 73.8 })).toEqual([
      [18.6, 73.8],
      [18.6, 73.9],
      [18.5, 73.9],
      [18.5, 73.8],
    ])
  })
})
