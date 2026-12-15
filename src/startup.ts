export type StartupStatus = 'preparing' | 'ready' | 'failed';

// One boot per page. Returning to the title only observes this gate.
export class StartupGate {
 status: StartupStatus = 'preparing';
 message = '正在准备校园……';
 private listeners = new Set<() => void>();
 private running?: Promise<void>;
 subscribe(listener: () => void) { this.listeners.add(listener); listener(); return () => this.listeners.delete(listener); }
 private notify() { this.listeners.forEach(listener => listener()); }
 stage(message: string) { if (this.status === 'preparing') { this.message = message; this.notify(); } }
 fail(error?: unknown) {
  this.status = 'failed';
  const detail = error instanceof Error && error.message ? `（${error.message}）` : '';
  this.message = `校园加载失败${detail}，请重新加载。已保存的新生资料不会被清除。`;
  this.notify();
 }
 start(prepare: () => Promise<void>): Promise<void> {
  if (!this.running) this.running = Promise.resolve().then(prepare).then(() => {
   if (this.status !== 'failed') { this.status = 'ready'; this.message = ''; this.notify(); }
  }).catch(error => { console.error('Campus startup failed:', error); this.fail(error); });
  return this.running;
 }
}

// This deadline applies ONLY to optional typography, never to campus assets.
export async function waitForFont(load: () => Promise<unknown[]>, fallbackMs = 1500): Promise<boolean> {
 let timer: ReturnType<typeof setTimeout> | undefined;
 try {
  return await Promise.race([
   Promise.resolve().then(load).then(fonts => fonts.length > 0, () => false),
   new Promise<boolean>(resolve => { timer = setTimeout(() => resolve(false), fallbackMs); }),
  ]);
 } finally { clearTimeout(timer); }
}
