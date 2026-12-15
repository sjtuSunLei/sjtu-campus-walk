import type { NpcId } from './characters';

export type SpriteId = 'player' | NpcId;
export type Direction = 'down' | 'left' | 'right' | 'up';
export const spriteFiles: Record<SpriteId, string> = {
 player: 'campus-v1/player-walk-v1.png',
 gate_guard: 'campus-v1/gate-guard-walk-v1.png',
 senior_guide: 'campus-v1/senior-guide-walk-v1.png',
 roommate: 'campus-v1/xiaoyu-walk-v1.png',
 library_assistant: 'campus-v1/library-assistant-walk-v1.png',
 official_notice: 'campus-v1/official-notice-walk-v1.png',
 canteen_staff: 'campus-v1/canteen-staff-walk-v1.png',
 repair_worker: 'campus-v1/repair-worker-walk-v1.png',
};
// Eight active sheets: player and seven NPCs. Rows: front, left, right, back.
// Each 96 × 128 sheet has three 32 × 32 frames per direction; the middle is idle.
export const directionRows: Record<Direction, number> = { down: 0, left: 1, right: 2, up: 3 };
export const spriteKey = (id: SpriteId) => `campus-character-${id}`;
export const spriteUrl = (id: SpriteId) => `${import.meta.env.BASE_URL}assets/characters/${spriteFiles[id]}`;
export const idleFrame = (direction: Direction) => directionRows[direction] * 3 + 1;
export const walkKey = (id: SpriteId, direction: Direction) => `${spriteKey(id)}-${direction}`;

// CSS crops exactly one original 32 px frame and enlarges by an integer factor.
export function portrait(id: SpriteId, className = '') {
 return `<span class="sprite ${className}" aria-hidden="true" style="--sprite-url:url('${spriteUrl(id)}')"></span>`;
}
