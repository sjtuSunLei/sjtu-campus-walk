import Phaser from 'phaser';
import { characters, type Character } from '../data/characters';
import { contains, MAP_PREVIEW, MAP_ROOT, places, SPAWN, WORLD } from '../data/map';
import { campusManifest } from '../data/campusManifest';
import { state } from '../state';
import { createCharacterAnimations, preloadCharacters } from './art';
import { idleFrame, spriteFiles, spriteKey, walkKey, type Direction, type SpriteId } from '../data/sprites';
import { currentLife, minutesUntil, nextLife, pointAlongPath, validateLives, walkingMinutes, type NpcLife, type Schedule } from '../data/npcLife';
import { activityLocations, npcInitialLocation, type ActivityLocation, type MapPoint } from '../data/npcRoutes';
import { roadCellAt, validateRoadMask, type RoadMask } from '../data/roadMask';
import { createPathFinder, type PathFinder } from './pathfinding';
import { advanceClock, clockReading } from './gameClock';

type Point = { x: number; y: number };
type TiledObject = Point & { width: number; height: number; rotation: number; polygon?: Point[] };
type MapLayer = {
 name: string; type: string; image?: string; imagewidth?: number; imageheight?: number; objects?: TiledObject[];
};
type Block = { polygon: Phaser.Geom.Polygon; bounds: Phaser.Geom.Rectangle; edges: Phaser.Geom.Line[] };
type ActorRoute = { path: MapPoint[]; duration: number; elapsed: number };
type NpcActor = {
 character: Character;
 sprite: Phaser.GameObjects.Sprite;
 label: Phaser.GameObjects.Text;
 life: NpcLife;
 scheduleFrom: string;
 locationId: string;
 place: string;
 activity: string;
 logical: MapPoint;
 route?: ActorRoute;
 visualPath: MapPoint[];
 visualTarget?: MapPoint;
 destinationId?: string;
 nextLocationId?: string;
 nextFrom?: string;
 travelMinutes?: number;
 direction: Direction;
};
const labelActivity = (activity: string) => Array.from(activity).slice(0, 12).join('');
const ACTOR_CLEARANCE = 24;
const NPC_RENDER_SPEED = 105;

function collisionBlocks(layers: MapLayer[]): Block[] {
 const background = layers.find(layer => layer.type === 'imagelayer');
 if (background?.image !== campusManifest.background || background.imagewidth !== WORLD.width ||
     background.imageheight !== WORLD.height) throw new Error('Campus image metadata does not match the map');
 const layer = layers.find(layer => layer.name === campusManifest.collisionLayer && layer.type === 'objectgroup');
 if (!layer?.objects?.length) throw new Error('Campus collision layer is missing');
 return layer.objects.map(object => {
  const { x, y, width, height, rotation, polygon } = object;
  if (!Number.isFinite(x) || !Number.isFinite(y) || rotation !== 0 ||
      (polygon ? !Array.isArray(polygon) || polygon.length < 3 : !(width > 0 && height > 0))) {
   throw new Error('Invalid campus collision object');
  }
  const points = polygon
   ? polygon.map(point => ({ x: x + point.x, y: y + point.y }))
   : [{ x, y }, { x: x + width, y }, { x: x + width, y: y + height }, { x, y: y + height }];
  if (points.some(point => !Number.isFinite(point.x) || !Number.isFinite(point.y))) throw new Error('Invalid collision coordinates');
  const shape = new Phaser.Geom.Polygon(points);
  const bounds = Phaser.Geom.Rectangle.FromPoints(points);
  const edges = points.map((point, index) => {
   const next = points[(index + 1) % points.length];
   return new Phaser.Geom.Line(point.x, point.y, next.x, next.y);
  });
  return { polygon: shape, bounds, edges };
 });
}

export class CampusScene extends Phaser.Scene {
 player!: Phaser.Physics.Arcade.Sprite;
 private blocks: Block[] = [];
 private npcs: Character[] = [];
 private actors: NpcActor[] = [];
 private keys = new Set<string>();
 private lastPlace = '';
 private nearby?: Character;
 private bubble!: Phaser.GameObjects.Text;
 private npcLabels: Phaser.GameObjects.Text[] = [];
 private facing: Direction = 'down';
 private activeNpc?: Character['id'];
 private lastClockLabel = '';
  private findRoute!: PathFinder;
 onInteract: (npc: Character) => void = () => {};
 onLocation: (id: string) => void = () => {};
 onPosition: (x: number, y: number) => void = () => {};
 onStartupError: (error: Error) => void = () => {};
 onStartupReady: () => void = () => {};
  onClock: (label: string) => void = () => {};
 labelFont = 'Fusion Pixel, Microsoft YaHei, sans-serif';
 private loadFailed = false;
 private roadMask!: RoadMask;
 constructor() { super('campus'); }
 get mapDiagnostics() {
  return {
   ...WORLD, background: MAP_PREVIEW,
   npcs: this.actors.map(({ character: { id, x, y } }) => ({ id, x, y, status: this.npcStatus(id) })),
   spawn: { ...SPAWN }, playerDepth: this.player?.depth,
   player: { texture: this.player?.texture.key, frame: this.player?.frame.name, facing: this.facing, animation: this.player?.anims.currentAnim?.key, playing: this.player?.anims.isPlaying, body: this.player?.body && { width: this.player.body.width, height: this.player.body.height } },
   characterTextures: (Object.keys(spriteFiles) as SpriteId[]).filter(id => this.textures.exists(spriteKey(id))).map(spriteKey),
   interactionHint: this.bubble?.visible ? this.bubble.text : '',
   collisionShapes: this.blocks.length,
   roadMaskCells: this.roadMask?.rows.reduce(
    (total, row) => total + Array.from(row).filter(value => value === '1').length, 0),
  };
 }
 preload() {
  this.events.once(Phaser.Scenes.Events.CREATE, () => {
   if (!this.loadFailed && this.player) this.game.events.once(Phaser.Core.Events.POST_RENDER, () => this.onStartupReady());
  });
  this.load.on('loaderror', (file: Phaser.Loader.File) => {
   this.loadFailed = true; this.onStartupError(new Error(`Campus resource failed: ${file.key}`));
  });
  preloadCharacters(this);
  this.load.image('campus-background', MAP_PREVIEW);
  this.load.json('campus-objects', MAP_ROOT + campusManifest.objectMap);
  this.load.json('campus-road-mask', MAP_ROOT + campusManifest.roadMask);
  this.load.json('npc-life', `${import.meta.env.BASE_URL}data/npc-life.json`);
 }
 create() {
  if (this.loadFailed) return;
  try {
   if (!this.cache.json.exists('campus-objects')) throw new Error('Campus map is missing');
   for (const key of ['campus-background', ...(Object.keys(spriteFiles) as SpriteId[]).map(spriteKey)]) {
    if (!this.textures.exists(key)) throw new Error(`Campus texture is missing: ${key}`);
   }
   for (const key of ['campus-objects', 'campus-road-mask', 'npc-life']) {
    if (!this.cache.json.exists(key)) throw new Error(`Campus data is missing: ${key}`);
   }
   this.createCampus();
  } catch (error) {
   this.loadFailed = true; this.onStartupError(error instanceof Error ? error : new Error('Campus scene could not be created'));
  }
 }
 private createCampus() {
  createCharacterAnimations(this);
  const background = this.add.image(0, 0, 'campus-background').setOrigin(0);
  if (background.width !== WORLD.width || background.height !== WORLD.height) throw new Error('Campus image dimensions changed');
  this.blocks = collisionBlocks(this.cache.json.get('campus-objects').layers);
  this.roadMask = this.cache.json.get('campus-road-mask') as RoadMask;
  validateRoadMask(this.roadMask, WORLD);
  this.findRoute = createPathFinder(
   (x, y) => this.blocked(x, y) || !roadCellAt(this.roadMask, x, y));
  const lives = this.cache.json.get('npc-life') as Record<string, NpcLife>;
  const lifeErrors = validateLives(lives, activityLocations);
  if (lifeErrors.length) throw new Error(`NPC life plan is invalid: ${lifeErrors[0]}`);
  for (const location of Object.values(activityLocations)) {
   if (this.blocked(location.x, location.y)) throw new Error(`NPC location intersects collision: ${location.id}`);
  }
  this.npcs = characters.map(character => ({ ...character }));
  if (this.blocked(SPAWN.x, SPAWN.y)) throw new Error('Campus spawn intersects a collision object');
  this.physics.world.setBounds(0, 0, WORLD.width, WORLD.height);
  this.player = this.physics.add.sprite(SPAWN.x, SPAWN.y, spriteKey('player'), idleFrame('down')).setDepth(85);
  this.player.body!.setSize(14, 12); (this.player.body as Phaser.Physics.Arcade.Body).setOffset(9, 19);
  this.npcs.forEach(npc => {
   const life = lives[npc.id] as NpcLife;
   if (!life) throw new Error(`NPC life plan is missing: ${npc.id}`);
   const initial = currentLife(life, clockReading(state.clock).minuteOfDay);
   const location = activityLocations[initial.locationId || npcInitialLocation[npc.id]];
   if (!location) throw new Error(`NPC initial location is missing: ${npc.id}`);
   npc.x = location.x;
   npc.y = location.y;
   const sprite = this.add.sprite(npc.x, npc.y, spriteKey(npc.id), idleFrame('down')).setDepth(85);
   if (npc.id === 'official_notice') sprite.setTint(0xffdca3);
   const label = this.add.text(npc.x, npc.y - 38, `${npc.name}\n${labelActivity(initial.activity)}`, {
    fontSize: '12px', fontFamily: this.labelFont, color: '#fff0c9', stroke: '#2b2925', strokeThickness: 3,
    align: 'center',
   }).setOrigin(.5).setDepth(110);
   this.npcLabels.push(label);
   const actor: NpcActor = {
    character: npc, sprite, label, life, scheduleFrom: initial.from,
    locationId: initial.locationId, place: location.name, activity: initial.activity,
    logical: { x: npc.x, y: npc.y }, visualPath: [], direction: 'down',
   };
   this.planNext(actor, initial);
   this.actors.push(actor);
  });
  this.bubble = this.add.text(0, 0, 'E 交谈', { fontSize: '12px', fontFamily: this.labelFont, color: '#3b3129', backgroundColor: '#f1ddaf', padding: { x: 8, y: 4 } }).setOrigin(.5).setDepth(120);
  this.cameras.main.setBounds(0, 0, WORLD.width, WORLD.height).startFollow(this.player, true, .13, .13);
  this.cameras.main.setRoundPixels(true);
  const keydown = (event: KeyboardEvent) => {
   if ((event.target as HTMLElement)?.matches('input,textarea,select')) return;
   const key = event.key.toLowerCase();
   if (['arrowup', 'arrowdown', 'arrowleft', 'arrowright', ' '].includes(key)) event.preventDefault();
   if (state.phase !== 'exploring') return;
   this.keys.add(key);
   if (event.repeat) return;
   if (key === 'e' && this.nearby) {
    event.preventDefault(); // Opening an input dialog must not also type this E.
    this.onInteract(this.nearby);
   }
  };
  const keyup = (event: KeyboardEvent) => this.keys.delete(event.key.toLowerCase());
  const blur = () => this.stopMoving();
  window.addEventListener('keydown', keydown); window.addEventListener('keyup', keyup); window.addEventListener('blur', blur);
  document.addEventListener('visibilitychange', blur);
  this.events.once('shutdown', () => { window.removeEventListener('keydown', keydown); window.removeEventListener('keyup', keyup); window.removeEventListener('blur', blur); document.removeEventListener('visibilitychange', blur); });
 }
 private blocked(x: number, y: number) {
  // The player's feet use the same 14 × 12 footprint as the original scene.
  const feet = new Phaser.Geom.Rectangle(x - 7, y + 3, 14, 12);
  if (feet.left < 0 || feet.top < 0 || feet.right > WORLD.width || feet.bottom > WORLD.height) return true;
  return this.blocks.some(({ polygon, bounds, edges }) => {
   if (!Phaser.Geom.Intersects.RectangleToRectangle(feet, bounds)) return false;
   return polygon.contains(feet.left, feet.top) ||
    edges.some(edge => Phaser.Geom.Intersects.LineToRectangle(edge, feet));
  });
 }
 private move(x: number, y: number) {
  // Small steps keep the feet out of thin or diagonal edges, including during slow frames.
  const steps = Math.max(1, Math.ceil(Math.hypot(x, y) / 3));
  let nextX = this.player.x, nextY = this.player.y;
  for (let i = 0; i < steps; i++) {
   if (x && !this.blocked(nextX + x / steps, nextY)) nextX += x / steps;
   if (y && !this.blocked(nextX, nextY + y / steps)) nextY += y / steps;
  }
  if (nextX !== this.player.x || nextY !== this.player.y) this.player.body!.reset(nextX, nextY);
 }
 stopMoving() { this.keys.clear(); this.player?.setVelocity(0, 0); }
  returnToGate() { if (!this.player) return; this.stopMoving(); this.facing = 'down'; this.player.body!.reset(SPAWN.x, SPAWN.y); }
  setDialogue(id?: Character['id']) { this.activeNpc = id; }
 npcStatus(id: Character['id']) {
  const actor = this.actors.find(item => item.character.id === id);
  const reading = clockReading(state.clock);
  if (!actor) return {
   place: '校园里', activity: '正在忙自己的事',
   game_day: reading.day, game_minute: reading.minuteOfDay,
  };
  const talking = state.phase === 'dialogue' && this.activeNpc === id;
  const activity = talking ? '交谈中' : actor.destinationId
   ? `前往${activityLocations[actor.destinationId].name}` : actor.activity;
  return {
   place: talking || !actor.destinationId ? actor.place : `前往${activityLocations[actor.destinationId].name}的步道上`,
   activity, game_day: reading.day, game_minute: reading.minuteOfDay,
  };
 }
 resetNpcs() {
  const minute = clockReading(state.clock).minuteOfDay;
  for (const actor of this.actors) {
   const schedule = currentLife(actor.life, minute);
   const location = activityLocations[schedule.locationId];
   actor.scheduleFrom = schedule.from;
   actor.locationId = schedule.locationId;
   actor.place = location.name;
   actor.activity = schedule.activity;
   actor.destinationId = undefined;
   actor.route = undefined;
   actor.visualPath = [];
   actor.visualTarget = undefined;
   actor.logical = { x: location.x, y: location.y };
   this.planNext(actor, schedule);
   actor.sprite.setPosition(location.x, location.y);
   actor.sprite.anims.stop();
   actor.sprite.setFrame(idleFrame(actor.direction));
   actor.character.x = location.x;
   actor.character.y = location.y;
   actor.label.setPosition(location.x, location.y - 38);
   actor.label.setText(`${actor.character.name}\n${labelActivity(actor.activity)}`);
  }
 }
 update(_time: number, delta: number) {
  if (this.loadFailed || !this.player) return;
  const canExplore = state.phase === 'exploring';
  this.actors.forEach(actor => actor.label.setVisible(
   state.phase !== 'dialogue' &&
   Phaser.Math.Distance.Between(actor.sprite.x, actor.sprite.y, this.player.x, this.player.y) < 140,
  ));
  const dx = Number(this.keys.has('d') || this.keys.has('arrowright')) - Number(this.keys.has('a') || this.keys.has('arrowleft'));
  const dy = Number(this.keys.has('s') || this.keys.has('arrowdown')) - Number(this.keys.has('w') || this.keys.has('arrowup'));
  const oldX = this.player.x, oldY = this.player.y;
  if (canExplore && (dx || dy)) {
   const step = 185 * Math.min(delta, 50) / 1000 / Math.hypot(dx, dy);
   this.move(dx * step, dy * step);
   this.facing = dx ? (dx < 0 ? 'left' : 'right') : (dy < 0 ? 'up' : 'down');
   this.player.play(walkKey('player', this.facing), true);
  } else {
   this.player.anims.stop(); this.player.setFrame(idleFrame(this.facing));
  }
  const didMove = Math.hypot(this.player.x - oldX, this.player.y - oldY) > 0.01;
  const gameMs = advanceClock(
   state.clock, delta, state.phase, didMove, document.visibilityState !== 'hidden');
  const gameMinutes = gameMs / 60_000;
  const reading = clockReading(state.clock);
  const clockLabel = `第${reading.day}天 ${reading.label}`;
  if (clockLabel !== this.lastClockLabel) {
   this.lastClockLabel = clockLabel;
   this.onClock(clockLabel);
  }
  if (document.visibilityState !== 'hidden' &&
      (state.phase === 'exploring' || state.phase === 'dialogue')) {
   this.updateNpcLife(reading.minuteOfDay, delta, gameMinutes);
  }
  this.nearby = this.npcs.filter(n => Phaser.Math.Distance.Between(n.x, n.y, this.player.x, this.player.y) <= 65).sort((a, b) => Phaser.Math.Distance.Between(a.x, a.y, this.player.x, this.player.y) - Phaser.Math.Distance.Between(b.x, b.y, this.player.x, this.player.y))[0];
  this.bubble.setVisible(!!this.nearby && canExplore);
  if (this.nearby) this.bubble.setPosition(this.nearby.x, this.nearby.y + 32);
  const place = places.find(p => contains(p.region, this.player.x, this.player.y));
  const id = place?.id || 'path';
  if (id !== this.lastPlace) { this.lastPlace = id; this.onLocation(id); }
  this.onPosition(this.player.x, this.player.y);
 }
 private updateNpcLife(minute: number, delta: number, gameMinutes: number) {
  for (const actor of this.actors) {
   const schedule = currentLife(actor.life, minute);
   this.syncSchedule(actor, schedule);
   this.departForNext(actor, minute);
   const talking = state.phase === 'dialogue' && this.activeNpc === actor.character.id;
   if (talking) {
    actor.sprite.anims.stop();
    actor.sprite.setFrame(idleFrame(actor.direction));
   } else {
    this.advanceLogical(actor, gameMinutes, minute);
    this.followLogical(actor, delta, minute);
    if (!actor.destinationId) {
     actor.sprite.anims.stop();
     actor.sprite.setFrame(idleFrame(actor.direction));
    }
   }
   const displayActivity = talking ? '交谈中' : actor.destinationId
    ? `前往${activityLocations[actor.destinationId].name}` : actor.activity;
   const expected = `${actor.character.name}\n${labelActivity(displayActivity)}`;
   if (actor.label.text !== expected) actor.label.setText(expected);
   actor.character.x = actor.sprite.x;
   actor.character.y = actor.sprite.y;
   actor.label.setPosition(actor.sprite.x, actor.sprite.y - 38);
  }
 }
 private syncSchedule(actor: NpcActor, schedule: Schedule) {
  if (actor.scheduleFrom === schedule.from) return;
  actor.scheduleFrom = schedule.from;
  if (actor.destinationId === schedule.locationId) {
   actor.activity = schedule.activity;
   this.planNext(actor, schedule);
   return;
  }
  if (actor.locationId === schedule.locationId) {
   const location = activityLocations[schedule.locationId];
   actor.place = location.name;
   actor.activity = schedule.activity;
   actor.destinationId = undefined;
   actor.route = undefined;
   this.planNext(actor, schedule);
   return;
  }
  const location = activityLocations[schedule.locationId];
  this.startRoute(actor, location, schedule);
  this.planNext(actor, schedule);
 }
 private planNext(actor: NpcActor, current: Schedule) {
  const next = nextLife(actor.life, current);
  if (next.locationId === current.locationId) {
   actor.nextLocationId = undefined;
   actor.nextFrom = undefined;
   actor.travelMinutes = undefined;
   return;
  }
  const path = this.findRoute(
   activityLocations[current.locationId], activityLocations[next.locationId]);
  actor.nextLocationId = path ? next.locationId : undefined;
  actor.nextFrom = path ? next.from : undefined;
  actor.travelMinutes = path ? walkingMinutes(path, actor.life.speed) : undefined;
 }
 private departForNext(actor: NpcActor, minute: number) {
  if (actor.destinationId || !actor.nextLocationId || !actor.nextFrom || !actor.travelMinutes) return;
  const remaining = minutesUntil(actor.nextFrom, minute);
  if (remaining > 0 && remaining <= actor.travelMinutes) {
   this.startRoute(actor, activityLocations[actor.nextLocationId],
    nextLife(actor.life, currentLife(actor.life, minute)), remaining);
  }
 }
 private startRoute(actor: NpcActor, location: ActivityLocation, schedule: Schedule, duration?: number) {
  const path = this.findRoute(actor.logical, location);
  if (!path || path.length < 2) {
   actor.destinationId = undefined;
   actor.route = undefined;
   actor.place = '校园步道';
   actor.activity = '在校园步道';
   return;
  }
  actor.destinationId = location.id;
  actor.route = {
   path,
   duration: Math.max(0.1, duration ?? walkingMinutes(path, actor.life.speed)),
   elapsed: 0,
  };
  actor.visualPath = [];
  actor.visualTarget = undefined;
  actor.place = `前往${location.name}的步道上`;
  actor.activity = schedule.activity;
 }
 private advanceLogical(actor: NpcActor, gameMinutes: number, _minute: number) {
  if (!actor.route || gameMinutes <= 0) return;
  actor.route.elapsed = Math.min(actor.route.duration, actor.route.elapsed + gameMinutes);
  const progress = actor.route.elapsed / actor.route.duration;
  actor.logical = pointAlongPath(actor.route.path, progress);
  if (progress >= 1) actor.route = undefined;
 }
 private followLogical(actor: NpcActor, delta: number, minute: number) {
  const dx = actor.logical.x - actor.sprite.x;
  const dy = actor.logical.y - actor.sprite.y;
  const distance = Math.hypot(dx, dy);
  if (distance <= 0.75) {
   actor.sprite.setPosition(actor.logical.x, actor.logical.y);
   actor.sprite.anims.stop();
   actor.sprite.setFrame(idleFrame(actor.direction));
   actor.visualPath = [];
   actor.visualTarget = undefined;
   if (actor.destinationId) {
    actor.locationId = actor.destinationId;
    actor.place = activityLocations[actor.destinationId].name;
    actor.destinationId = undefined;
    actor.activity = currentLife(actor.life, minute).activity;
   }
   return;
  }
  if (!actor.visualPath.length || !actor.visualTarget ||
      Math.hypot(actor.logical.x - actor.visualTarget.x, actor.logical.y - actor.visualTarget.y) > 48) {
   const path = this.findRoute({ x: actor.sprite.x, y: actor.sprite.y }, actor.logical);
   actor.visualPath = path && path.length > 1 ? path.slice(1) : [];
   actor.visualTarget = { ...actor.logical };
  }
  const target = actor.visualPath[0];
  if (!target) return;
  const targetDx = target.x - actor.sprite.x;
  const targetDy = target.y - actor.sprite.y;
  const targetDistance = Math.hypot(targetDx, targetDy);
  if (targetDistance <= 0.01) {
   actor.visualPath.shift();
   return;
  }
  const step = Math.min(targetDistance, NPC_RENDER_SPEED * Math.min(delta, 50) / 1000);
  if (step > 0) {
   const nextX = actor.sprite.x + targetDx / targetDistance * step;
   const nextY = actor.sprite.y + targetDy / targetDistance * step;
   const clear = this.actorClearance(actor, nextX, nextY);
   if (!this.blocked(nextX, nextY) && clear) {
    actor.sprite.x = nextX;
    actor.sprite.y = nextY;
    if (Math.abs(targetDx) >= 0.5 || Math.abs(targetDy) >= 0.5) {
     actor.direction = Math.abs(targetDx) > Math.abs(targetDy)
      ? (targetDx < 0 ? 'left' : 'right') : (targetDy < 0 ? 'up' : 'down');
    }
    const animation = walkKey(actor.character.id, actor.direction);
    if (!actor.sprite.anims.isPlaying || actor.sprite.anims.currentAnim?.key !== animation) {
     actor.sprite.play(animation, true);
    }
    if (targetDistance <= step + 0.01) actor.visualPath.shift();
   } else if (!clear) {
    actor.sprite.anims.stop();
    actor.sprite.setFrame(idleFrame(actor.direction));
   } else {
    actor.visualPath = [];
    actor.visualTarget = undefined;
   }
  }
 }
 private actorClearance(actor: NpcActor, x: number, y: number) {
  return this.actors.every(other => other === actor ||
    Phaser.Math.Distance.Between(x, y, other.sprite.x, other.sprite.y) >= ACTOR_CLEARANCE);
 }
}
