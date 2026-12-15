import { identityLabels, type CampusIdentity, type Profile } from './state';
import type { AnswerSource } from './chat';
import type { RunProgress } from './data/dayGoals';
import { completedGoalCount, goalStatus } from './data/dayGoals';
import { sourceKindLabel } from './chatPresentation';

const escape = (value: string) => value.replace(/[&<>"']/g, char => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[char]!));
const row = (label: string, value: string) => `<div><dt>${escape(label)}</dt><dd>${escape(value)}</dd></div>`;

export function profileDetailsMarkup(profile: Profile | null) {
 if (!profile) return '<p class="profile-empty">还没有填写资料，可以先以「新同学」探索和交谈。</p>';
 return `<dl class="profile-fields">${[
  row('称呼', profile.nickname),
  row('入校身份', identityLabels[profile.identity] || identityLabels.student),
  row('学院或单位', profile.college || (profile.identity === 'student' ? profile.major : identityLabels[profile.identity])),
  row('兴趣', profile.interests || '暂未填写'),
  row('当前困惑', profile.concern || '暂未填写'),
 ].join('')}</dl>`;
}

export const collegeOptions = [
 '电子信息与电气工程学院',
 '机械与动力工程学院',
 '船舶海洋与建筑工程学院',
 '材料科学与工程学院',
 '数学科学学院',
 '物理与天文学院',
 '生命科学技术学院',
 '人文学院',
 '其他学院或尚未确定',
] as const;

export function identityLabel(identity: CampusIdentity) {
 return identityLabels[identity];
}

export function guardRegistrationMarkup(profile: Profile | null, message = '') {
 const value = (key: keyof Profile) => escape(String(profile?.[key] || ''));
 const identity: CampusIdentity = profile?.identity || 'student';
 const college = profile?.college || (identity === 'student' ? profile?.major || '' : '');
 const option = (id: CampusIdentity, label: string, detail: string) => `<label class="identity-option">
  <input type="radio" name="identity" value="${id}" ${identity === id ? 'checked' : ''}/>
  <span><strong>${label}</strong><small>${detail}</small></span>
 </label>`;
 return `<form id="profile-form" class="profile-form guard-registration" data-identity="${identity}">
  <p class="registration-lead">陈师傅先确认你的入校身份。这里只保存游戏内称呼和身份，不代替真实校门核验。</p>
  ${message ? `<p class="registration-message" role="status">${escape(message)}</p>` : ''}
  <label class="profile-field"><span>怎么称呼你（必填）</span><input name="nickname" value="${value('nickname')}" maxlength="24" required autocomplete="nickname"/></label>
  <fieldset class="identity-options"><legend>入校身份</legend>
   ${option('student', '学生', '选择所在学院')}
   ${option('visitor', '参观访客', '查看访客入校说明')}
   ${option('staff', '教职工', '按校内身份入校')}
  </fieldset>
  <label class="profile-field college-field"><span>所在学院（学生必填）</span>
   <select name="college">
    <option value="">请选择学院</option>
    ${collegeOptions.map(item => `<option value="${escape(item)}" ${college === item ? 'selected' : ''}>${escape(item)}</option>`).join('')}
   </select>
  </label>
  <aside id="visitor-access" class="access-note" aria-live="polite">
   <strong>访客与校外车辆不能直接刷过思源门。</strong>
   <p>参观访客需要由校内接待单位按学校现行流程登记，校外车辆不能从思源门驶入。具体材料和入口以保卫处最新说明为准。</p>
   <a href="https://bwc.sjtu.edu.cn/" target="_blank" rel="noopener noreferrer">打开保卫处官网核对访客入校规定</a>
  </aside>
  <aside id="student-access" class="access-note" aria-live="polite">
   <strong>学生凭校园卡或思源码，按学校现行的校门管理要求进入。</strong>
   <p>这个页面记录的是游戏里的学院身份，不会替你完成真实的入校登记。</p>
  </aside>
  <aside id="staff-access" class="access-note" aria-live="polite">
   <strong>教职工凭校园卡或思源码，按学校现行的校门管理要求进入。</strong>
   <p>如果携带访客或车辆，需要走对应的访客登记流程。</p>
  </aside>
  <label class="profile-field"><span>兴趣（选填）</span><input name="interests" value="${value('interests')}" maxlength="120"/></label>
  <label class="profile-field"><span>最近在想什么（选填）</span><textarea name="concern" maxlength="240" rows="2">${value('concern')}</textarea></label>
  <button id="save-profile" class="pixel-button" type="submit">保存入校登记</button>
 </form>`;
}

export function profileEditorMarkup(profile: Profile | null) {
 return guardRegistrationMarkup(profile);
}
export function dayGoalsMarkup(progress: RunProgress) {
 const goals = goalStatus(progress);
 return `<p class="goal-progress">已完成 ${completedGoalCount(progress)} / ${goals.length}</p><ol class="goal-list">${goals.map(goal =>
  `<li class="${goal.complete ? 'complete' : ''}"><span aria-hidden="true">${goal.complete ? '✓' : '○'}</span><div><strong>${escape(goal.label)}</strong><small>${escape(goal.hint)}</small></div></li>`
 ).join('')}</ol>`;
}

// Presentation only: evidence identity, filtering and deduplication remain upstream.
export function sourceArticleMarkup(source: AnswerSource) {
 const labels: Record<string, string> = { minhang: '闵行校区', xuhui: '徐汇校区', undergraduate: '本科生', undergraduate_new: '本科新生', domestic_undergraduate_new: '国内本科新生', international_undergraduate_new: '国际本科新生', graduate: '研究生', student: '在校学生', all: '未限定' };
 const scopeText = (values: string[]) => values.map(value => value === 'unknown' ? '未注明' : labels[value] || value).join('、') || '未限定';
 const verified = new Date(source.verified_at);
 const verifiedText = `${Number.isNaN(verified.getTime()) ? source.verified_at : verified.toLocaleString('zh-CN', { timeZone: 'Asia/Shanghai' })}（北京时间）`;
 const range = `${source.validity.from || '起始日期未注明'} 至 ${source.validity.until || '结束日期未注明'}`;
 const validity = source.validity.certainty === 'unknown' ? `有效期未知；${range}` : range;
 const link = /^https:\/\//i.test(source.url) ? `<a href="${escape(source.url)}" target="_blank" rel="noopener noreferrer">查看原始资料 ↗</a>` : '';
 return `<article><header class="source-title"><h3>${escape(source.title)}</h3>${link}</header><dl class="source-fields">${[
  row('发布方', source.publisher),
  row('资料性质', `${source.source_type === 'student_community' ? '学生社区资料（非官方）' : source.source_type === 'official' ? '官方资料' : source.source_type === 'wiki' ? 'Wiki 社区资料' : '登记资料'} · ${sourceKindLabel(source.kind)}`),
  row(source.source_type === 'student_community' ? '查询时间' : '最后核验', verifiedText),
  row('适用范围', `${scopeText(source.scope.campuses)}；${scopeText(source.scope.populations)}；学年：${scopeText(source.scope.academic_years)}；学院：${scopeText(source.scope.colleges)}`),
  row('有效期', validity),
  row('适用限制', source.limitations),
  source.attribution ? row('署名', source.attribution) : '',
 ].join('')}</dl></article>`;
}
