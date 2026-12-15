// The view supplies a measurement using its actual font and available height.
// Pages partition the original string without removing whitespace or punctuation.
export function dialoguePages(text: string, fits: (value: string) => boolean): string[] {
 const chars = Array.from(text), pages: string[] = [];
 let offset = 0;
 while (offset < chars.length) {
  let low = 1, high = chars.length - offset, fit = 0;
  while (low <= high) {
   const middle = (low + high) >>> 1;
   if (fits(chars.slice(offset, offset + middle).join(''))) { fit = middle; low = middle + 1; }
   else high = middle - 1;
  }
  fit = Math.max(1, fit);
  const candidate = chars.slice(offset, offset + fit).join('');
  if (offset + fit < chars.length) {
   const boundary = candidate.search(/[。！？；\n][^。！？；\n]*$/);
   const end = Array.from(candidate.slice(0, boundary + 1)).length;
   if (end > fit * .6) fit = end;
  }
  pages.push(chars.slice(offset, offset + fit).join('')); offset += fit;
 }
 return pages.length ? pages : [''];
}
