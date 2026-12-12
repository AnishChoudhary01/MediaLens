import type { Platform } from './types'

// Conservative presentation boundary for this workspace. Not a claim of legal clearance.
// YouTube remains available for collection/source inspection; no derived charts or predictions.
export const canAnalyzePlatform = (platform: Platform) => platform === 'bluesky'
