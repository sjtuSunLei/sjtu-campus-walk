export type RoadMask = {
 cellSize: number;
 width: number;
 height: number;
 rows: string[];
};

export function validateRoadMask(mask: RoadMask, world: { width: number; height: number }) {
 if (!Number.isInteger(mask.cellSize) || mask.cellSize < 8 ||
     mask.width * mask.cellSize !== world.width ||
     mask.height * mask.cellSize !== world.height ||
     mask.rows.length !== mask.height ||
     mask.rows.some(row => row.length !== mask.width || /[^01]/.test(row))) {
  throw new Error('Campus road mask does not match the map');
 }
}

export function roadCellAt(mask: RoadMask, x: number, y: number) {
 const column = Math.floor(x / mask.cellSize);
 const row = Math.floor(y / mask.cellSize);
 if (column < 0 || row < 0 || column >= mask.width || row >= mask.height) return false;
 return mask.rows[row][column] === '1';
}
