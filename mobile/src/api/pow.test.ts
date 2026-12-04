import { sha256 } from "@noble/hashes/sha256";
import { bytesToHex } from "@noble/hashes/utils";

import { leadingZeroBits, solveChallenge } from "./pow";

describe("leadingZeroBits", () => {
  it.each([
    [[0x80], 0],
    [[0x40], 1],
    [[0x01], 7],
    [[0x00, 0x0f], 12],
    [[0x00, 0x00, 0x00], 24],
  ])("counts bits in %j", (bytes, expected) => {
    expect(leadingZeroBits(Uint8Array.from(bytes))).toBe(expected);
  });
});

describe("solveChallenge", () => {
  it("finds a solution the server's check accepts", async () => {
    const nonce = "0123456789abcdef0123456789abcdef";
    const bits = 12;
    const solution = await solveChallenge(nonce, bits);
    const digest = sha256(`${nonce}:${solution}`);
    expect(leadingZeroBits(digest)).toBeGreaterThanOrEqual(bits);
    expect(bytesToHex(digest)).toMatch(/^[0-9a-f]+$/);
  });
});
