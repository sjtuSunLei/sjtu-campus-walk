import { spawnPoints } from './map';

export type NpcId = 'gate_guard' | 'senior_guide' | 'roommate' | 'library_assistant' | 'official_notice' | 'canteen_staff' | 'repair_worker';
export type Character = { id: NpcId; name: string; role: string; x: number; y: number; color: number; initials: string };
export const characters: Character[] = [
 { id: 'gate_guard', name: '陈师傅', role: '校门保安', ...spawnPoints.gate_guard, color: 0x425969, initials: '陈' },
 { id: 'senior_guide', name: '小田', role: '学姐', ...spawnPoints.senior_guide, color: 0xa66a52, initials: '田' },
 { id: 'roommate', name: '小雨', role: '同届室友', ...spawnPoints.roommate, color: 0x748253, initials: '雨' },
 { id: 'library_assistant', name: '小孙', role: '图书馆助理', ...spawnPoints.library_assistant, color: 0x617d91, initials: '孙' },
 { id: 'official_notice', name: '小布', role: '校园通知员', ...spawnPoints.official_notice, color: 0xb98a45, initials: '布' },
 { id: 'canteen_staff', name: '周阿姨', role: '一餐工作人员', ...spawnPoints.canteen_staff, color: 0x9a5b42, initials: '周' },
 { id: 'repair_worker', name: '王师傅', role: '宿舍维修师傅', ...spawnPoints.repair_worker, color: 0x41454c, initials: '王' },
];
