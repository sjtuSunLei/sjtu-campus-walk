import type { Provider } from './chat';

// Presentation only: keep the provider response and stored history untouched.
export function dialogueReply(text: string, provider?: Provider): string {
 return text;
}

export function dialogueMode(provider?: Provider, expressionPath?: string | null): string {
 if (expressionPath === 'agent_tools') return '校园工具检索 · 模型综合';
 return provider === 'openai_compatible' ? '模型回答 · 一般交谈（非校规）' : '';
}

export function sourceKindLabel(kind: string): string {
 if (kind === 'student_review') return '学生社区评价';
 if (kind === 'forum_post') return '水源社区帖子';
 if (kind === 'official_web') return '官网实时资料';
 return kind === 'life_advice' ? '一般建议' : kind === 'general_intro' ? '一般介绍' : '规定资料';
}
