import Phaser from 'phaser';
import { directionRows, spriteFiles, spriteKey, spriteUrl, walkKey, type Direction, type SpriteId } from '../data/sprites';

export function preloadCharacters(scene: Phaser.Scene) {
 for (const id of Object.keys(spriteFiles) as SpriteId[]) {
  scene.load.spritesheet(spriteKey(id), spriteUrl(id), { frameWidth: 32, frameHeight: 32 });
 }
}

export function createCharacterAnimations(scene: Phaser.Scene) {
 for (const id of Object.keys(spriteFiles) as SpriteId[]) {
  scene.textures.get(spriteKey(id)).setFilter(Phaser.Textures.FilterMode.NEAREST);
  for (const [direction, row] of Object.entries(directionRows)) {
   const key = walkKey(id, direction as Direction);
   if (!scene.anims.exists(key)) scene.anims.create({ key,
    // Alternate left step, planted frame, right step, planted frame so the
    // three supplied walking drawings form one continuous gait.
    frames: [0, 1, 2, 1].map(frame => ({
     key: spriteKey(id), frame: row * 3 + frame,
    })),
    frameRate: 9, repeat: -1,
   });
  }
 }
}
