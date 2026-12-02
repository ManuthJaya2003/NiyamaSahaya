export function floatToPcm16(samples: Float32Array, sampleRate: number): Int16Array {
  if (!Number.isFinite(sampleRate) || sampleRate <= 0) {
    throw new RangeError("sampleRate must be a positive finite number");
  }
  const outputLength = Math.floor((samples.length * 16000) / sampleRate);
  const output = new Int16Array(outputLength);
  const ratio = sampleRate / 16000;

  for (let index = 0; index < outputLength; index += 1) {
    const position = index * ratio;
    const start = Math.floor(position);
    const end = Math.min(start + 1, samples.length - 1);
    const fraction = position - start;
    const sample = Math.max(-1, Math.min(1, samples[start] * (1 - fraction) + samples[end] * fraction));
    output[index] = Math.round(sample < 0 ? sample * 0x8000 : sample * 0x7fff);
  }
  return output;
}

export function pcm16ToBase64(samples: Int16Array): string {
  const bytes = new Uint8Array(samples.length * 2);
  const view = new DataView(bytes.buffer);
  samples.forEach((sample, index) => view.setInt16(index * 2, sample, true));
  let binary = "";
  for (const byte of bytes) binary += String.fromCharCode(byte);
  return btoa(binary);
}
