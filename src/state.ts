import { createClock, clockReading, type GameClock } from './game/gameClock';
import { createRunProgress, type RunProgress } from './data/dayGoals';

export type CampusIdentity = 'student' | 'visitor' | 'staff';
export type Profile = {
 nickname: string;
 identity: CampusIdentity;
 college: string;
 major: string;
 interests: string;
 concern: string;
};
export const identityLabels: Record<CampusIdentity, string> = {
 student: '学生',
 visitor: '参观访客',
 staff: '教职工',
};
const KEY = 'sjtu-campus-profile-v1';
export function readProfile(): Profile | null {
 try {
  const value: unknown = JSON.parse(localStorage.getItem(KEY) || 'null');
  if (!value || typeof value !== 'object') return null;
  const p = value as Record<string, unknown>;
  if (typeof p.nickname !== 'string' || !p.nickname.trim()) return null;
  const identity: CampusIdentity = p.identity === 'visitor' || p.identity === 'staff'
   ? p.identity : 'student';
  const college = typeof p.college === 'string' ? p.college.slice(0, 60)
   : identity === 'student' && typeof p.major === 'string' ? p.major.slice(0, 60) : '';
  const major = typeof p.major === 'string' && p.major.trim()
   ? p.major.slice(0, 60) : college || identityLabels[identity];
  if (!major.trim()) return null;
  return {
   nickname: p.nickname.slice(0, 24),
   identity,
   college,
   major,
   interests: typeof p.interests === 'string' ? p.interests.slice(0, 120) : '',
   concern: typeof p.concern === 'string' ? p.concern.slice(0, 240) : '',
  };
 } catch { return null; }
}
export type GamePhase = 'title' | 'intro' | 'exploring' | 'dialogue' | 'overview' | 'pause';
export const state = { profile: readProfile(), phase: 'title' as GamePhase, clock: createClock() as GameClock, progress: createRunProgress() as RunProgress };
export function resetRun() {
 state.clock = createClock();
 state.progress = createRunProgress();
}
export function gameClockLabel() {
 const reading = clockReading(state.clock);
 return `第${reading.day}天 ${reading.label}`;
}
export function saveProfile(profile: Profile): boolean {
 state.profile = profile;
 try { localStorage.setItem(KEY, JSON.stringify(profile)); return true; } catch { return false; }
}
export function clearProfile(): boolean {
 state.profile = null;
 try { localStorage.removeItem(KEY); return true; } catch { return false; }
}
