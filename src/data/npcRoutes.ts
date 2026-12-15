import type { NpcId } from './characters';

export type MapPoint = { x: number; y: number };
export type ActivityLocation = MapPoint & { id: string; name: string };

export const activityLocations: Record<string, ActivityLocation> = {
 campusGate: { id: 'campusGate', name: '思源门', x: 428, y: 1068 },
 gateBooth: { id: 'gateBooth', name: '校门岗亭', x: 380, y: 1040 },
 westTeachingSenior: { id: 'westTeachingSenior', name: '中院教学楼', x: 592, y: 644 },
 westTeachingRoommate: { id: 'westTeachingRoommate', name: '西区教学楼', x: 606, y: 666 },
 dormRoommate: { id: 'dormRoommate', name: '西区宿舍', x: 864, y: 807 },
 dormSenior: { id: 'dormSenior', name: '学生公寓', x: 820, y: 840 },
 library: { id: 'library', name: '包玉刚图书馆', x: 543, y: 400 },
 libraryOfficial: { id: 'libraryOfficial', name: '包玉刚图书馆', x: 580, y: 430 },
 eastNotice: { id: 'eastNotice', name: '东区教学楼公告栏', x: 1332, y: 672 },
 canteenSenior: { id: 'canteenSenior', name: '第一餐饮大楼', x: 832, y: 444 },
 canteenRoommate: { id: 'canteenRoommate', name: '第一餐饮大楼', x: 872, y: 460 },
 canteenOfficial: { id: 'canteenOfficial', name: '第一餐饮大楼', x: 912, y: 444 },
 lakeSenior: { id: 'lakeSenior', name: '思源湖', x: 650, y: 430 },
 lakeLibrary: { id: 'lakeLibrary', name: '思源湖', x: 688, y: 442 },
 southTrack: { id: 'southTrack', name: '南区体育场', x: 1090, y: 783 },
 canteenStaffWork: { id: 'canteenStaffWork', name: '第一餐饮大楼', x: 940, y: 320 },
 canteenStaffRest: { id: 'canteenStaffRest', name: '第一餐饮大楼员工休息角', x: 800, y: 320 },
 dormStaffRest: { id: 'dormStaffRest', name: '西区员工宿舍', x: 950, y: 770 },
 dormRepairDesk: { id: 'dormRepairDesk', name: '西区维修点', x: 900, y: 790 },
 dormRepairRound: { id: 'dormRepairRound', name: '西区宿舍公共区域', x: 940, y: 830 },
 canteenRepair: { id: 'canteenRepair', name: '第一餐饮大楼', x: 850, y: 320 },
};

export const npcInitialLocation: Record<NpcId, string> = {
 gate_guard: 'campusGate',
 senior_guide: 'westTeachingSenior',
 roommate: 'dormRoommate',
 library_assistant: 'library',
 official_notice: 'eastNotice',
 canteen_staff: 'canteenStaffWork',
 repair_worker: 'dormRepairRound',
};
