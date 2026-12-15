import { campusManifest } from './campusManifest';

export type Rect = { x: number; y: number; w: number; h: number };
export type PlaceId = 'campus_gate' | 'freshman_dorm' | 'canteen_1' | 'bao_library' | 'teaching_zone' | 'eiee_lawn' | 'east_teaching_zone' | 'south_track';
export type Place = { id: PlaceId; name: string; short: string; description: string; x: number; y: number; region: Rect };
export const MAP_ROOT = `${import.meta.env.BASE_URL}${campusManifest.directory}/`;
export const MAP_PREVIEW = MAP_ROOT + campusManifest.background;
export const WORLD = { width: campusManifest.width, height: campusManifest.height };

// Sprite centers from the TMX layer “出生点与交互预留”.
export const spawnPoints = {
 player: { x: 340, y: 1097 },
 gate_guard: { x: 428, y: 1068 },
 roommate: { x: 864, y: 807 },
 library_assistant: { x: 543, y: 400 },
 senior_guide: { x: 592, y: 644 },
 official_notice: { x: 1332, y: 672 },
 canteen_staff: { x: 960, y: 475 },
 repair_worker: { x: 940, y: 830 },
};
export const SPAWN = spawnPoints.player;

export const places: Place[] = [
 { id: 'campus_gate', name: '思源门／校门入口', short: '思源门', description: '过桥前可以在校门外遇见陈师傅', x: 340, y: 1016, region: { x: 270, y: 882, w: 195, h: 225 } },
 { id: 'freshman_dorm', name: '学生公寓西一区', short: '西区宿舍', description: '在楼门前遇见小雨', x: 850, y: 772, region: { x: 770, y: 681, w: 190, h: 151 } },
 { id: 'canteen_1', name: '第一餐饮大楼', short: '一餐', description: '西区用餐地点', x: 872, y: 420, region: { x: 773, y: 313, w: 200, h: 169 } },
 { id: 'bao_library', name: '包玉刚图书馆及思源湖', short: '图书馆 · 思源湖', description: '从湖边步道通往包图', x: 527, y: 375, region: { x: 242, y: 246, w: 459, h: 183 } },
 { id: 'teaching_zone', name: '上院、中院、下院教学区', short: '西区教学楼', description: '在中院门前遇见小田', x: 603, y: 620, region: { x: 527, y: 429, w: 177, h: 321 } },
 { id: 'eiee_lawn', name: '电院大草坪', short: '电院大草坪', description: '致远湖附近的草坪', x: 1647, y: 625, region: { x: 1460, y: 503, w: 396, h: 233 } },
 { id: 'east_teaching_zone', name: '东上院、东中院、东下院教学区', short: '东区教学楼', description: '沿步道探访三栋教学楼', x: 1336, y: 655, region: { x: 1242, y: 502, w: 192, h: 332 } },
 { id: 'south_track', name: '南区体育场', short: '南区体育场', description: '宿舍以东的跑道和球场', x: 1090, y: 783, region: { x: 960, y: 676, w: 264, h: 166 } },
];
export function contains(r: Rect, x: number, y: number) { return x >= r.x && x < r.x + r.w && y >= r.y && y < r.y + r.h; }
