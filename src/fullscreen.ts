// Standard browser fullscreen; no game/chat state is owned by this controller.
export function setupFullscreen(target: HTMLElement, stopMoving: () => void) {
 const doc = target.ownerDocument;
 const button = doc.createElement('button');
 button.id = 'fullscreen-toggle'; button.type = 'button'; button.className = 'fullscreen-toggle';
 const notice = doc.createElement('p'); notice.id = 'fullscreen-notice'; notice.setAttribute('role', 'status');
 target.append(button, notice);
 let pending = false, exitGuardUntil = 0, wasFullscreen = false;
 const active = () => doc.fullscreenElement === target;
 const sync = () => {
  const now = active();
  if (wasFullscreen && !now) exitGuardUntil = performance.now() + 250;
  wasFullscreen = now;
  button.hidden = !doc.fullscreenEnabled || typeof target.requestFullscreen !== 'function';
  button.textContent = now ? '退出全屏' : '全屏'; button.setAttribute('aria-pressed', String(now));
  button.disabled = pending;
 };
 const change = () => { stopMoving(); notice.textContent = ''; sync(); };
 const toggle = async () => {
  if (pending) return;
  pending = true; sync(); notice.textContent = ''; stopMoving();
  const focusBefore = doc.activeElement as HTMLElement | null;
  try { if (active()) await doc.exitFullscreen(); else await target.requestFullscreen(); }
  catch { notice.textContent = '暂时无法切换全屏，可以继续使用普通窗口。'; }
  finally {
   pending = false; sync();
   if (target.dataset.phase === 'exploring') doc.getElementById('game')?.focus();
   else if (focusBefore?.isConnected) focusBefore.focus();
  }
 };
 button.addEventListener('click', () => { void toggle(); });
 doc.addEventListener('fullscreenchange', change);
 sync();
 return {
  consumeEscape(event: KeyboardEvent) {
   if (event.key !== 'Escape' || event.isComposing || event.keyCode === 229) return false;
   if (active()) {
    // Some browsers consume Esc themselves; others deliver it to the page.
    // Never let the same key also dismiss a game overlay.
    if (!pending && !event.repeat) void toggle();
    return true;
   }
   // A bounded guard also works when the browser consumes the keyup event.
   // The existing game handler separately ignores all auto-repeat keydowns.
   if (performance.now() < exitGuardUntil) return true;
   return false;
  },
 };
}
