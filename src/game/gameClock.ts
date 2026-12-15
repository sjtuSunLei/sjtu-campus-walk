import type { GamePhase } from '../state';

const MINUTE_MS = 60_000;
const DAY_MINUTES = 24 * 60;
const START_MINUTE = 8 * 60;
export const CLOCK_RATES = { move: 8, idle: 120, dialogue: 4 } as const;
const IDLE_GRACE_MS = 1_000;
const MAX_FRAME_MS = 100;

export type GameClock = {
 elapsedGameMs: number;
 stationaryMs: number;
};

export function createClock(): GameClock {
 return { elapsedGameMs: START_MINUTE * MINUTE_MS, stationaryMs: 0 };
}

export function advanceClock(clock: GameClock, deltaMs: number, phase: GamePhase, didMove: boolean, visible: boolean) {
 const before = clock.elapsedGameMs;
 const frameMs = Math.max(0, Math.min(deltaMs, MAX_FRAME_MS));
 if (!visible || (phase !== 'exploring' && phase !== 'dialogue')) {
  clock.stationaryMs = 0;
  return 0;
 }
 if (phase === 'dialogue' || didMove) {
  clock.stationaryMs = 0;
  clock.elapsedGameMs += frameMs * (phase === 'dialogue' ? CLOCK_RATES.dialogue : CLOCK_RATES.move);
  return clock.elapsedGameMs - before;
 }
 const graceRemaining = IDLE_GRACE_MS - clock.stationaryMs;
 const graceMs = Math.min(frameMs, Math.max(0, graceRemaining));
 clock.stationaryMs += graceMs;
 clock.elapsedGameMs += graceMs * CLOCK_RATES.move + (frameMs - graceMs) * CLOCK_RATES.idle;
 return clock.elapsedGameMs - before;
}

export function clockReading(clock: GameClock) {
 const totalMinutes = Math.floor(clock.elapsedGameMs / MINUTE_MS);
 const minuteOfDay = totalMinutes % DAY_MINUTES;
 const hour = String(Math.floor(minuteOfDay / 60)).padStart(2, '0');
 const minute = String(minuteOfDay % 60).padStart(2, '0');
 return {
  day: Math.floor(totalMinutes / DAY_MINUTES) + 1,
  minuteOfDay,
  label: `${hour}:${minute}`,
 };
}
