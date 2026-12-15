import type { MapPoint } from '../data/npcRoutes';

type Blocked = (x: number, y: number) => boolean;
type SearchOptions = { step?: number; maxNodes?: number };
export type PathFinder = (start: MapPoint, target: MapPoint) => MapPoint[] | null;

const key = (x: number, y: number) => `${x},${y}`;

export function createPathFinder(blocked: Blocked, options: SearchOptions = {}): PathFinder {
 const cache = new Map<string, boolean>();
 const cached = (x: number, y: number) => {
  const id = key(x, y);
  if (!cache.has(id)) cache.set(id, blocked(x, y));
  return cache.get(id)!;
 };
 return (start, target) => findPath(start, target, cached, options);
}

export function findPath(start: MapPoint, target: MapPoint, blocked: Blocked, options: SearchOptions = {}): MapPoint[] | null {
 const step = options.step ?? 16;
 const maxNodes = options.maxNodes ?? 25_000;
 const startCell = nearestOpenCell(start, blocked, step);
 const targetCell = nearestOpenCell(target, blocked, step);
 if (!startCell || !targetCell) return null;
 const queue = [startCell];
 const previous = new Map<string, MapPoint>();
 const visited = new Set<string>([key(startCell.x, startCell.y)]);
 let head = 0;
 let found = false;
 const directions = [[1, 0], [-1, 0], [0, 1], [0, -1], [1, 1], [1, -1], [-1, 1], [-1, -1]];
 while (head < queue.length && visited.size < maxNodes) {
  const current = queue[head++];
  if (current.x === targetCell.x && current.y === targetCell.y) { found = true; break; }
  for (const [dx, dy] of directions) {
   const next = { x: current.x + dx, y: current.y + dy };
   const id = key(next.x, next.y);
   if (visited.has(id)) continue;
   const wx = next.x * step;
   const wy = next.y * step;
   if (blocked(wx, wy)) continue;
   if (dx && dy) {
    if (blocked(current.x * step + dx * step, current.y * step) ||
        blocked(current.x * step, current.y * step + dy * step)) continue;
   }
   visited.add(id);
   previous.set(id, current);
   queue.push(next);
  }
 }
 if (!found) return null;
 const cells: MapPoint[] = [];
 let current = targetCell;
 while (true) {
  cells.push(current);
  if (current.x === startCell.x && current.y === startCell.y) break;
  const parent = previous.get(key(current.x, current.y));
  if (!parent) return null;
  current = parent;
 }
 cells.reverse();
 const raw = cells.map(point => ({ x: point.x * step, y: point.y * step }));
 raw[0] = { x: start.x, y: start.y };
 raw[raw.length - 1] = { x: target.x, y: target.y };
 return smoothPath(raw, blocked);
}

function smoothPath(points: MapPoint[], blocked: Blocked) {
 if (points.length <= 2) return points;
 const result = [points[0]];
 let anchor = 0;
 while (anchor < points.length - 1) {
  let next = points.length - 1;
  while (next > anchor + 1 && !clearLine(points[anchor], points[next], blocked)) next--;
  result.push(points[next]);
  anchor = next;
 }
 return result;
}

function nearestOpenCell(point: MapPoint, blocked: Blocked, step: number): MapPoint | null {
 const base = { x: Math.round(point.x / step), y: Math.round(point.y / step) };
 for (let radius = 0; radius <= 4; radius++) {
  const candidates: MapPoint[] = [];
  for (let dy = -radius; dy <= radius; dy++) {
   for (let dx = -radius; dx <= radius; dx++) {
    if (Math.max(Math.abs(dx), Math.abs(dy)) !== radius) continue;
    const cell = { x: base.x + dx, y: base.y + dy };
    const world = { x: cell.x * step, y: cell.y * step };
    if (!blocked(world.x, world.y) && clearLine(point, world, blocked)) candidates.push(cell);
   }
  }
  if (candidates.length) {
   return candidates.sort((a, b) =>
    Math.hypot(a.x * step - point.x, a.y * step - point.y) -
    Math.hypot(b.x * step - point.x, b.y * step - point.y))[0];
  }
 }
 return null;
}

function clearLine(a: MapPoint, b: MapPoint, blocked: Blocked): boolean {
 const distance = Math.hypot(b.x - a.x, b.y - a.y);
 // Quarter-pixel sampling catches diagonal corner grazes used by smoothing.
 const steps = Math.max(1, Math.ceil(distance * 4));
 for (let index = 1; index <= steps; index++) {
  const ratio = index / steps;
  if (blocked(a.x + (b.x - a.x) * ratio, a.y + (b.y - a.y) * ratio)) return false;
 }
 return true;
}
