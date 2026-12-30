/** Display-only amplitude envelope. Never modifies or exports audio. */
export function waveformPeaks(channels: Float32Array[], bins = 800): number[] {
  if (!channels.length || !channels[0].length) return [];
  const length = channels[0].length;
  const count = Math.min(bins, length);
  return Array.from({ length: count }, (_, index) => {
    let peak = 0;
    for (const channel of channels) {
      for (let i = Math.floor(index * length / count); i < Math.floor((index + 1) * length / count); i++) {
        if (Number.isFinite(channel[i])) peak = Math.max(peak, Math.abs(channel[i]));
      }
    }
    return Math.min(1, peak);
  });
}
export function clock(seconds: number) {
  if (!Number.isFinite(seconds)) return '0:00';
  return `${Math.floor(seconds / 60)}:${Math.floor(seconds % 60).toString().padStart(2, '0')}`;
}
