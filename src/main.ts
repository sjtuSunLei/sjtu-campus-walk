import Phaser from 'phaser';
import './style.css';
import './gameExperience.css';
import { CampusScene } from './game/CampusScene';
import { renderShell, setupUI } from './ui';
import { state } from './state';
import { places, contains } from './data/map';
import { StartupGate, waitForFont } from './startup';

document.title = '交大新生校园探索';
renderShell();
const scene = new CampusScene();
const startup = new StartupGate();
setupUI(scene, startup);
void startup.start(async () => {
 const fontLoaded = await waitForFont(() => document.fonts.load('12px "Fusion Pixel"'));
 if (!fontLoaded) scene.labelFont = 'Microsoft YaHei, PingFang SC, sans-serif';
 startup.stage('正在加载校园与人物……');
 await startGame();
});
function startGame(): Promise<void> {
return new Promise((resolve, reject) => {
 const bootError = () => reject(new Error('Campus initialization failed'));
 window.addEventListener('error', bootError);
 const unsubscribe = startup.subscribe(() => {
  if (startup.status !== 'preparing') { window.removeEventListener('error', bootError); unsubscribe(); }
 });
 scene.onStartupError = reject;
 // Scene CREATE + first POST_RENDER, not merely loader or engine completion.
 scene.onStartupReady = resolve;
const host = document.getElementById('game')!;
const game = new Phaser.Game({
 type: Phaser.AUTO, parent: host, width: host.clientWidth, height: host.clientHeight,
 backgroundColor: '#a9bf89', pixelArt: true, roundPixels: true,
 physics: { default: 'arcade', arcade: { gravity: { x: 0, y: 0 }, debug: false } },
 scale: { mode: Phaser.Scale.RESIZE }, scene: [scene],
 input: { keyboard: false },
});
new ResizeObserver(() => game.scale.resize(host.clientWidth, host.clientHeight)).observe(host);
// Read-only acceptance information in development, never shipped in the production build.
if (import.meta.env.DEV) Object.defineProperty(window, '__campus', { get: () => ({ phase: state.phase, x: scene.player?.x, y: scene.player?.y, cameraX: scene.cameras.main?.scrollX, cameraY: scene.cameras.main?.scrollY, location: places.find(p => scene.player && contains(p.region, scene.player.x, scene.player.y))?.name || '校园步道', map: scene.mapDiagnostics }) });
});
}
