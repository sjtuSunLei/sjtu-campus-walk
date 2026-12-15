import type { NpcId } from './characters';

export type Schedule = { from: string; to: string; locationId: string; place: string; activity: string };
export type NpcLife = {
 summary: string;
 goals: string[];
 relationships: string[];
 schedule: Schedule[];
 speed: number;
};
export type NpcLives = Record<NpcId, NpcLife>;
const GAME_MINUTES_PER_REAL_SECOND_AT_IDLE = 0.5;

export const minuteOfDay = (value: string) => {
 const [hour, minutes] = value.split(':').map(Number);
 return hour * 60 + minutes;
};

export function currentLife(life: NpcLife, current = 8 * 60): Schedule {
 return life.schedule.find(entry => {
  const from = minuteOfDay(entry.from);
  const to = minuteOfDay(entry.to);
  return from <= to ? current >= from && current < to : current >= from || current < to;
 }) || life.schedule[0];
}

export function nextLife(life: NpcLife, current: Schedule): Schedule {
 const index = life.schedule.findIndex(entry => entry.from === current.from);
 return life.schedule[(index + 1) % life.schedule.length];
}

export function minutesUntil(time: string, current: number): number {
 return (minuteOfDay(time) - current + 1440) % 1440;
}

export function walkingMinutes(path: { x: number; y: number }[], speed: number): number {
 const distance = path.slice(1).reduce((total, point, index) =>
  total + Math.hypot(point.x - path[index].x, point.y - path[index].y), 0);
 return Math.max(1, Math.ceil(distance / Math.max(1, speed) * GAME_MINUTES_PER_REAL_SECOND_AT_IDLE));
}

export function pointAlongPath(path: { x: number; y: number }[], progress: number) {
 const start = path[0];
 if (progress <= 0 || path.length === 1) return { ...start };
 const lengths = path.slice(1).map((point, index) =>
  Math.hypot(point.x - path[index].x, point.y - path[index].y));
 const total = lengths.reduce((sum, length) => sum + length, 0);
 if (progress >= 1 || total === 0) return { ...path.at(-1)! };
 let remaining = total * progress;
 for (let index = 0; index < lengths.length; index++) {
  if (remaining <= lengths[index]) {
   const ratio = lengths[index] ? remaining / lengths[index] : 0;
   return {
    x: path[index].x + (path[index + 1].x - path[index].x) * ratio,
    y: path[index].y + (path[index + 1].y - path[index].y) * ratio,
   };
  }
  remaining -= lengths[index];
 }
 return { ...path.at(-1)! };
}

export function validateLives(lives: Record<string, NpcLife>, locations: Record<string, unknown>): string[] {
 const errors: string[] = [];
 for (const [npcId, life] of Object.entries(lives)) {
  if (npcId.startsWith('_')) continue;
  if (!life.summary || !life.goals.length || !life.relationships.length || !life.schedule.length || !(life.speed > 0)) errors.push(`${npcId}: invalid life metadata`);
  const segments: { from: number; to: number }[] = [];
  for (const [index, item] of life.schedule.entries()) {
   const from = minuteOfDay(item.from);
   const to = minuteOfDay(item.to);
   if (!/^\d{2}:\d{2}$/.test(item.from) || !/^\d{2}:\d{2}$/.test(item.to) || from === to ||
       from < 0 || from >= 1440 || to < 0 || to >= 1440) errors.push(`${npcId}: invalid schedule ${index + 1}`);
   if (!item.locationId || !locations[item.locationId]) errors.push(`${npcId}: unknown location ${item.locationId || '(empty)'}`);
   if (from < to) segments.push({ from, to });
   else {
    segments.push({ from, to: 1440 });
    segments.push({ from: 0, to });
   }
  }
  segments.sort((a, b) => a.from - b.from);
  if (segments[0]?.from !== 0 || segments.at(-1)?.to !== 1440) errors.push(`${npcId}: schedule does not cover the full day`);
  for (let index = 1; index < segments.length; index++) {
   if (segments[index].from < segments[index - 1].to) errors.push(`${npcId}: schedule overlaps at minute ${segments[index].from}`);
  }
 }
 return errors;
}
