import type { NpcId } from './characters';
import type { PlaceId } from './map';

export type RunProgress = {
 met: Set<NpcId>;
 visited: Set<PlaceId>;
 used: Set<'course' | 'official'>;
};

export type FirstDayGoal = {
 id: string;
 label: string;
 hint: string;
 done: (progress: RunProgress) => boolean;
};

export const createRunProgress = (): RunProgress => ({
 met: new Set(),
 visited: new Set(),
 used: new Set(),
});

export const firstDayGoals: FirstDayGoal[] = [
 { id: 'meet-guard', label: '在思源门完成入校登记', hint: '向陈师傅确认称呼、身份和学院', done: p => p.met.has('gate_guard') },
 { id: 'visit-canteen', label: '找到第一餐饮大楼', hint: '沿校园道路走到一餐', done: p => p.visited.has('canteen_1') },
 { id: 'ask-course', label: '向小田查询一次课程资料', hint: '向小田问课程或教师评价', done: p => p.used.has('course') },
 { id: 'visit-library', label: '找到包玉刚图书馆', hint: '沿湖边步道前往图书馆区域', done: p => p.visited.has('bao_library') },
 { id: 'ask-official', label: '向小布核对一条正式通知', hint: '向小布询问校园卡、医保或宿舍服务', done: p => p.used.has('official') },
 { id: 'ask-repair', label: '向王师傅问一次宿舍问题', hint: '在西区宿舍附近和王师傅交谈', done: p => p.met.has('repair_worker') },
];

export const goalStatus = (progress: RunProgress) =>
 firstDayGoals.map(goal => ({ ...goal, complete: goal.done(progress) }));

export const completedGoalCount = (progress: RunProgress) =>
 firstDayGoals.filter(goal => goal.done(progress)).length;
