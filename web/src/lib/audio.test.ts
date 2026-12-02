import { describe, expect, it } from "vitest";

import { floatToPcm16, pcm16ToBase64 } from "./audio";

describe("Live API audio conversion", () => {
  it("resamples microphone data to 16 kHz signed PCM", () => {
    const result = floatToPcm16(new Float32Array([-1, 0, 1]), 16000);

    expect(Array.from(result)).toEqual([-32768, 0, 32767]);
  });

  it("clamps out-of-range audio and downsamples the number of samples", () => {
    const result = floatToPcm16(new Float32Array([2, -2, 0.5, 0]), 32000);

    expect(result.length).toBe(2);
    expect(Array.from(result)).toEqual([32767, 16384]);
  });

  it("rejects invalid sample rates", () => {
    expect(() => floatToPcm16(new Float32Array([0]), 0)).toThrow(RangeError);
  });

  it("encodes little-endian PCM bytes as base64", () => {
    expect(pcm16ToBase64(new Int16Array([0x1234, -2]))).toBe("NBL+/w==");
  });
});
