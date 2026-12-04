import { sha256 } from "@noble/hashes/sha256";

// Mirrors backend/app/infra.py: find s with SHA-256("<nonce>:<s>") having `bits` leading zero bits.
export function leadingZeroBits(digest: Uint8Array): number {
  let bits = 0;
  for (const byte of digest) {
    if (byte === 0) {
      bits += 8;
      continue;
    }
    bits += Math.clz32(byte) - 24;
    break;
  }
  return bits;
}

// Yields to the event loop every `yieldEvery` tries so the UI stays responsive on mid-range phones.
export async function solveChallenge(nonce: string, bits: number, yieldEvery = 2000): Promise<string> {
  for (let i = 0; ; i += 1) {
    if (leadingZeroBits(sha256(`${nonce}:${i}`)) >= bits) return String(i);
    if (i % yieldEvery === yieldEvery - 1) await new Promise((resolve) => setTimeout(resolve, 0));
  }
}
