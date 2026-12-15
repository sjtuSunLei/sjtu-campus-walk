import type { Place } from './data/map';

// Presentation only: no game state, movement or chat ownership lives here.
const escape = (text: string) => text.replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' })[c]!);

export const titleMarkup = `<section class="title-screen"><h1>交大新生<br/><span>校园探索</span></h1><p class="title-subtitle">在闵行校区自由探索，与校园中的人们交谈</p><button id="start-button" class="pixel-button">开始游戏</button></section>`;

export const introMarkup = `<section class="intro-card" aria-labelledby="intro-title"><h2 id="intro-title">欢迎来到交大闵行校区</h2><p class="intro-copy">这里没有固定路线，你可以自由探索，向校园中的人物提问。</p><dl class="intro-controls"><div><dt><kbd>WASD</kbd> / <kbd>方向键</kbd></dt><dd>移动</dd></div><div><dt><kbd>E</kbd></dt><dd>靠近人物后交谈，可以自由输入问题</dd></div><div><dt><kbd>M</kbd></dt><dd>查看校园全图</dd></div><div><dt><kbd>Esc</kbd></dt><dd>打开菜单，或结束交谈</dd></div></dl><p class="intro-notice">进入校门后先和陈师傅确认称呼、身份和学院；之后按 Esc 打开手册，也能修改登记。其他人物是虚拟角色，有各自的日程和生活；正式校园通知请找东区公告栏的小布。</p><button id="enter-campus" class="pixel-button">进入校园</button></section>`;

export function overviewMarkup(places: readonly Place[], world: { width: number; height: number }, mapUrl: string, player: { x: number; y: number }): string {
 const unit = world.width / 4288;
 const pins = places.map((p, i) => `<g class="map-pin" data-place="${escape(p.id)}" tabindex="0" role="button" aria-pressed="false" aria-label="${i + 1} ${escape(p.name)}" transform="translate(${p.x} ${p.y}) scale(${unit})"><path class="pin-shape" d="M0,0 l-80,-90 v-110 h160 v110 Z"/><text class="pin-number" x="0" y="-115" text-anchor="middle" dominant-baseline="middle">${i + 1}</text></g>`).join('');
 const options = places.map((p, i) => `<button class="place-option" data-place="${escape(p.id)}" aria-pressed="false"><span class="place-number">${i + 1}</span><span class="place-name">${escape(p.name)}</span></button>`).join('');
 const labelX = player.x > world.width / 2 ? -90 : 90;
 const labelY = player.y < 180 * unit ? 115 : -75;
 return `<section class="overview-screen" role="dialog" aria-modal="true" aria-labelledby="overview-title"><div class="campus-map-panel"><header class="overview-header"><h2 id="overview-title">校园全图</h2><span>北 ↑</span><button id="close-map" class="pixel-button">合上地图 <kbd>M</kbd></button></header><div class="overview-content"><div class="overview-map"><svg viewBox="0 0 ${world.width} ${world.height}" preserveAspectRatio="xMidYMid meet" aria-label="闵行校区示意地图"><image href="${escape(mapUrl)}" width="${world.width}" height="${world.height}"/>${pins}<g class="player-marker" aria-label="你的位置" transform="translate(${player.x} ${player.y}) scale(${unit})"><path d="M0,-65 l65,65 l-65,65 l-65,-65 Z"/><circle r="20"/><text x="${labelX}" y="${labelY}" text-anchor="${labelX < 0 ? 'end' : 'start'}">你</text></g></svg></div><nav class="overview-places" aria-label="校园地点"><p class="map-list-label">选择地点以高亮位置</p>${options}<p id="map-selection" role="status">仅标记位置，不会传送</p></nav></div><footer class="overview-footer"><span>◆ 你的位置</span><span>布局经过简化，非真实比例</span></footer></div></section>`;
}
