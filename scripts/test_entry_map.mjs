import { readFile } from 'node:fs/promises';
import test from 'node:test';
import assert from 'node:assert/strict';
import ts from 'typescript';

const compile = text => ts.transpileModule(text, { compilerOptions: { target: ts.ScriptTarget.ES2022, module: ts.ModuleKind.ES2022 } }).outputText;
const moduleUrl = code => `data:text/javascript;base64,${Buffer.from(code).toString('base64')}`;
const { titleMarkup, introMarkup, overviewMarkup } = await import(moduleUrl(compile(await readFile(new URL('../src/entryMapView.ts', import.meta.url), 'utf8'))));
// Exercise the active places without loading Vite or Phaser in the test process.
const manifestUrl = moduleUrl(compile(await readFile(new URL('../src/data/campusManifest.ts', import.meta.url), 'utf8')));
const mapCode = compile(await readFile(new URL('../src/data/map.ts', import.meta.url), 'utf8'))
 .replace(/from ['"]\.\/campusManifest['"]/, `from '${manifestUrl}'`)
 .replaceAll('import.meta.env.BASE_URL', JSON.stringify('/'));
const { places, spawnPoints, contains, WORLD, MAP_PREVIEW } = await import(moduleUrl(mapCode));
const text = markup => markup.replace(/<[^>]*>/g, '').replace(/\s+/g, '');
const tags = (markup, tag) => [...markup.matchAll(new RegExp(`<${tag}\\b[^>]*>`, 'g'))].map(match => match[0]);
const attribute = (tag, name) => tag.match(new RegExp(`\\b${name}="([^"]*)"`))?.[1];
const mapUrl = MAP_PREVIEW;

test('title has one start action and preserves the campus exploration identity', () => {
 const buttons = tags(titleMarkup, 'button');
 assert.equal(buttons.length, 1); assert.equal(attribute(buttons[0], 'id'), 'start-button');
 assert.match(text(titleMarkup), /交大新生校园探索/);
 assert.match(text(titleMarkup), /在闵行校区自由探索，与校园中的人们交谈/);
 assert.doesNotMatch(titleMarkup, /<input\b|<form\b|<a\b|club_representative|阿棠/);
});

test('intro is one page with one entry action, usable controls and plain-language limits', () => {
 const buttons = tags(introMarkup, 'button');
 assert.equal(buttons.length, 1); assert.equal(attribute(buttons[0], 'id'), 'enter-campus');
 for (const control of ['WASD', '方向键', 'E', 'M', 'Esc']) assert.ok(introMarkup.includes(`<kbd>${control}</kbd>`));
 const prose = text(introMarkup);
 assert.match(prose, /没有固定路线/); assert.match(prose, /自由输入问题/);
 assert.match(prose, /虚拟角色/); assert.match(prose, /确认称呼、身份和学院/); assert.match(prose, /Esc/);
 assert.doesNotMatch(prose, /Agent|Mock|Provider|API|后端|RAG|下一页|上一页|跳过介绍|1\s*\/\s*3/i);
});

test('overview pairs all campus places with their controls on the new map', () => {
 const markup = overviewMarkup(places, WORLD, mapUrl, spawnPoints.player);
 assert.deepEqual(places.map(place => place.id), ['campus_gate', 'freshman_dorm', 'canteen_1', 'bao_library', 'teaching_zone', 'eiee_lawn', 'east_teaching_zone', 'south_track']);
 const markers = tags(markup, 'g').filter(tag => attribute(tag, 'data-place'));
 const controls = tags(markup, 'button').filter(tag => attribute(tag, 'data-place'));
 assert.deepEqual(markers.map(tag => attribute(tag, 'data-place')), places.map(place => place.id));
 assert.deepEqual(controls.map(tag => attribute(tag, 'data-place')), places.map(place => place.id));
 for (const [index, place] of places.entries()) {
  assert.equal(attribute(markers[index], 'aria-label'), `${index + 1} ${place.name}`);
  assert.equal(attribute(markers[index], 'role'), 'button'); assert.equal(attribute(markers[index], 'tabindex'), '0');
  assert.equal(attribute(markers[index], 'aria-pressed'), 'false');
  assert.equal(attribute(controls[index], 'aria-pressed'), 'false');
  assert.match(attribute(markers[index], 'transform'), new RegExp(`^translate\\(${place.x} ${place.y}\\) scale\\(`));
  assert.ok(contains(place.region, place.x, place.y), `marker lies in ${place.id}`);
  assert.ok(markup.includes(`>${place.name}</span>`), `visible place name: ${place.id}`);
 }
 assert.match(text(markup), /电院大草坪/);
 assert.match(text(markup), /东上院、东中院、东下院教学区/);
 assert.match(text(markup), /南区体育场/);
 assert.doesNotMatch(markup, /东区大转盘|社团游园会|阿棠|club_representative/);
});

test('overview uses the Minhang TMX render dimensions and unscaled world coordinates', () => {
 assert.equal(mapUrl, '/assets/maps/minhang-campus-v2/map.png');
 assert.deepEqual(WORLD, { width: 1920, height: 1152 });
 for (const player of [{ x: 0, y: 0 }, spawnPoints.player, { x: 1234.5, y: 563.75 }, { x: 1920, y: 1152 }]) {
  const markup = overviewMarkup(places, WORLD, mapUrl, player);
  assert.equal(attribute(tags(markup, 'svg')[0], 'viewBox'), '0 0 1920 1152');
  const image = tags(markup, 'image')[0];
  assert.equal(attribute(image, 'href'), mapUrl); assert.equal(attribute(image, 'width'), '1920'); assert.equal(attribute(image, 'height'), '1152');
  const marker = tags(markup, 'g').find(tag => attribute(tag, 'class') === 'player-marker');
  assert.ok(attribute(marker, 'transform').startsWith(`translate(${player.x} ${player.y}) scale(`));
  assert.match(text(markup), /北↑/); assert.match(text(markup), /布局经过简化，非真实比例/);
 }
});

test('the player and seven NPCs start at their new places', () => {
 const assignments = {
  player: 'campus_gate', gate_guard: 'campus_gate', roommate: 'freshman_dorm',
  library_assistant: 'bao_library', senior_guide: 'teaching_zone',
  official_notice: 'east_teaching_zone',
  canteen_staff: 'canteen_1', repair_worker: 'freshman_dorm',
 };
 for (const [id, place] of Object.entries(assignments)) {
  const point = spawnPoints[id];
  assert.equal(places.find(({ region }) => contains(region, point.x, point.y))?.id, place);
 }
});

test('walk animations use all supplied step frames with a stable gait', async () => {
 const art = await readFile(new URL('../src/game/art.ts', import.meta.url), 'utf8');
 assert.match(art, /\[0, 1, 2, 1\]/);
 assert.match(art, /frameRate: 9/);
 assert.match(art, /row \* 3 \+ frame/);
});

test('every NPC has a daily plan and a visible map routine', async () => {
 const lives = JSON.parse(await readFile(new URL('../public/data/npc-life.json', import.meta.url), 'utf8'));
 const lifeCode = compile(await readFile(new URL('../src/data/npcLife.ts', import.meta.url), 'utf8'));
 const routeCode = compile(await readFile(new URL('../src/data/npcRoutes.ts', import.meta.url), 'utf8'));
 const { currentLife, minutesUntil, nextLife, pointAlongPath, validateLives, walkingMinutes } = await import(moduleUrl(lifeCode));
 const { activityLocations, npcInitialLocation } = await import(moduleUrl(routeCode));
 assert.deepEqual(Object.keys(lives).filter(key => !key.startsWith('_')).sort(),
  ['canteen_staff', 'gate_guard', 'library_assistant', 'official_notice', 'repair_worker', 'roommate', 'senior_guide']);
 for (const [id, life] of Object.entries(lives).filter(([key]) => !key.startsWith('_'))) {
  assert.ok(life.summary && life.goals.length && life.schedule.length >= 3, id);
  assert.ok(Array.isArray(life.relationships) && life.relationships.length, id);
  assert.ok(life.schedule.every(item => item.locationId && activityLocations[item.locationId]), id);
  assert.ok(life.schedule.every(item => item.place && item.activity && item.from && item.to), id);
  assert.ok(life.speed > 0, id);
 }
 assert.equal(npcInitialLocation.official_notice, 'eastNotice');
 assert.deepEqual(validateLives(lives, activityLocations), []);
 const morning = currentLife(lives.official_notice, 10 * 60);
 assert.equal(morning.place, '东区教学楼公告栏');
 assert.match(morning.activity, /回答办事流程/);
 assert.equal(currentLife(lives.senior_guide, 11 * 60 + 29).locationId, 'westTeachingSenior');
 assert.equal(currentLife(lives.senior_guide, 11 * 60 + 30).locationId, 'canteenSenior');
 assert.equal(currentLife(lives.gate_guard, 5 * 60 + 59).locationId, 'gateBooth');
 assert.equal(currentLife(lives.gate_guard, 6 * 60).locationId, 'campusGate');
 assert.equal(currentLife(lives.canteen_staff, 8 * 60).locationId, 'canteenStaffWork');
 assert.equal(currentLife(lives.repair_worker, 8 * 60).locationId, 'dormRepairDesk');
 assert.equal(nextLife(lives.senior_guide, currentLife(lives.senior_guide, 8 * 60)).locationId, 'canteenSenior');
 assert.equal(minutesUntil('11:30', 11 * 60 + 15), 15);
 assert.equal(walkingMinutes([{ x: 0, y: 0 }, { x: 100, y: 0 }], 10), 5);
 assert.deepEqual(pointAlongPath([{ x: 0, y: 0 }, { x: 100, y: 0 }], 0.25), { x: 25, y: 0 });
 const canteenPoints = ['canteenSenior', 'canteenRoommate', 'canteenOfficial', 'canteenStaffWork', 'canteenRepair']
  .map(id => activityLocations[id]);
 for (let i = 0; i < canteenPoints.length; i++) {
  for (let j = i + 1; j < canteenPoints.length; j++) {
   assert.ok(Math.hypot(canteenPoints[i].x - canteenPoints[j].x, canteenPoints[i].y - canteenPoints[j].y) >= 40,
    `${canteenPoints[i].id} and ${canteenPoints[j].id} are too close`);
  }
 }
 assert.notEqual(activityLocations.dormStaffRest.x, activityLocations.dormRepairDesk.x);
 assert.notEqual(activityLocations.dormStaffRest.y, activityLocations.dormRepairDesk.y);
});

test('every scheduled transition has a collision-free path', async () => {
 const lives = JSON.parse(await readFile(new URL('../public/data/npc-life.json', import.meta.url), 'utf8'));
 const map = JSON.parse(await readFile(new URL('../public/assets/maps/minhang-campus-v2/map.json', import.meta.url), 'utf8'));
 const lifeCode = compile(await readFile(new URL('../src/data/npcLife.ts', import.meta.url), 'utf8'));
 const routeCode = compile(await readFile(new URL('../src/data/npcRoutes.ts', import.meta.url), 'utf8'));
 const pathCode = compile(await readFile(new URL('../src/game/pathfinding.ts', import.meta.url), 'utf8'));
 const roadCode = compile(await readFile(new URL('../src/data/roadMask.ts', import.meta.url), 'utf8'));
 const roadMask = JSON.parse(await readFile(new URL('../public/assets/maps/minhang-campus-v2/road-mask.json', import.meta.url), 'utf8'));
 const { activityLocations } = await import(moduleUrl(routeCode));
 const { walkingMinutes } = await import(moduleUrl(lifeCode));
 const { createPathFinder } = await import(moduleUrl(pathCode));
 const { validateRoadMask } = await import(moduleUrl(roadCode));
 validateRoadMask(roadMask, { width: 1920, height: 1152 });
 const objects = map.layers.find(layer => layer.name === 'collision').objects;
 const inside = (polygon, x, y) => {
  let result = false;
  for (let i = 0, j = polygon.length - 1; i < polygon.length; j = i++) {
   const a = polygon[i], b = polygon[j];
   if ((a.y > y) !== (b.y > y) && x < (b.x - a.x) * (y - a.y) / (b.y - a.y) + a.x) result = !result;
  }
  return result;
 };
 const orientation = (a, b, c) => (b.x - a.x) * (c.y - a.y) - (b.y - a.y) * (c.x - a.x);
 const intersects = (a, b, c, d) => orientation(a, b, c) * orientation(a, b, d) < 0 && orientation(c, d, a) * orientation(c, d, b) < 0;
 const blocked = (x, y) => {
  const feet = { left: x - 7, top: y + 3, right: x + 7, bottom: y + 15 };
  return objects.some(object => {
   if (!object.polygon) return !(feet.right < object.x || feet.left > object.x + object.width || feet.bottom < object.y || feet.top > object.y + object.height);
   const polygon = object.polygon.map(point => ({ x: object.x + point.x, y: object.y + point.y }));
   const corners = [{ x: feet.left, y: feet.top }, { x: feet.right, y: feet.top }, { x: feet.right, y: feet.bottom }, { x: feet.left, y: feet.bottom }];
   if (corners.some(point => inside(polygon, point.x, point.y))) return true;
   for (let i = 0; i < corners.length; i++) {
    const a = corners[i], b = corners[(i + 1) % corners.length];
    for (let j = 0; j < polygon.length; j++) if (intersects(a, b, polygon[j], polygon[(j + 1) % polygon.length])) return true;
   }
   return false;
  });
 };
 const onRoad = (x, y) => {
  const column = Math.floor(x / roadMask.cellSize);
  const row = Math.floor(y / roadMask.cellSize);
  return column >= 0 && row >= 0 && column < roadMask.width && row < roadMask.height &&
   roadMask.rows[row][column] === '1';
 };
 const findRoute = createPathFinder((x, y) => blocked(x, y) || !onRoad(x, y));
 for (const [npcId, life] of Object.entries(lives).filter(([key]) => !key.startsWith('_'))) {
  for (let index = 0; index < life.schedule.length; index++) {
   const from = activityLocations[life.schedule[index].locationId];
   const to = activityLocations[life.schedule[(index + 1) % life.schedule.length].locationId];
   if (from.id === to.id) continue;
   const path = findRoute(from, to);
   assert.ok(path, `${npcId}: no path ${from.id} -> ${to.id}`);
   assert.ok(path.every(point => !blocked(point.x, point.y) && onRoad(point.x, point.y)),
    `${npcId}: off-road or blocked waypoint ${from.id} -> ${to.id}`);
   assert.ok(walkingMinutes(path, life.speed) >= 1, `${npcId}: invalid walking time ${from.id} -> ${to.id}`);
  }
 }
});

test('overview only offers place highlighting and closing, without mutating location data', () => {
 const fixturePlaces = Object.freeze(places.map(place => Object.freeze({ ...place, region: Object.freeze({ ...place.region }) })));
 const player = Object.freeze({ x: 1648, y: 1356 });
 const before = JSON.stringify({ places: fixturePlaces, player });
 const markup = overviewMarkup(fixturePlaces, Object.freeze({ ...WORLD }), mapUrl, player);
 const buttons = tags(markup, 'button');
 assert.equal(buttons.length, fixturePlaces.length + 1);
 assert.equal(buttons.filter(tag => attribute(tag, 'id') === 'close-map').length, 1);
 assert.ok(buttons.every(tag => attribute(tag, 'id') === 'close-map' || attribute(tag, 'data-place')));
 assert.doesNotMatch(markup, /<a\b|<input\b|<form\b|\sonclick=|data-npc=/);
 assert.match(text(markup), /仅标记位置，不会传送/);
 assert.equal(JSON.stringify({ places: fixturePlaces, player }), before);
});

test('overview escapes names, identifiers and image attributes as data', () => {
 const place = { ...places[0], id: 'place" onfocus="bad', name: '<img src=x onerror=bad>&"\'校门' };
 const hostileUrl = '/preview.png?x=" onload="bad&y=<svg>';
 const markup = overviewMarkup([place], WORLD, hostileUrl, { x: 100, y: 100 });
 assert.doesNotMatch(markup, /<img\b|\sonfocus="|\sonload="|\sonerror="/);
 assert.equal(tags(markup, 'svg').length, 1);
 const marker = tags(markup, 'g').find(tag => attribute(tag, 'data-place'));
 assert.equal(attribute(marker, 'data-place'), 'place&quot; onfocus=&quot;bad');
 assert.ok(attribute(marker, 'aria-label').includes('&lt;img src=x onerror=bad&gt;&amp;&quot;&#39;校门'));
 assert.equal(attribute(tags(markup, 'image')[0], 'href'), '/preview.png?x=&quot; onload=&quot;bad&amp;y=&lt;svg&gt;');
});
