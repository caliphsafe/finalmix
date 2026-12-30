/** Browser transport only. Audio processing never runs here. */
export class StudioRequestError extends Error {
  constructor(message: string, public status = 0, public activeJob?: unknown) { super(message); }
}

export async function requestJson<T>(url: string, init: RequestInit = {}, options: {
  fetcher?: typeof fetch; timeoutMs?: number; retryDelayMs?: number;
} = {}): Promise<T> {
  const read = !init.method || init.method.toUpperCase() === 'GET';
  const attempts = read ? 3 : 1; // Never automatically repeat a mutation or a paid render.
  for (let attempt = 0; attempt < attempts; attempt++) {
    const controller = new AbortController();
    const abort = () => controller.abort();
    if (init.signal?.aborted) controller.abort();
    init.signal?.addEventListener('abort', abort, { once: true });
    const timer = setTimeout(abort, options.timeoutMs ?? 30_000);
    let failure: StudioRequestError;
    try {
      const response = await (options.fetcher ?? fetch)(url, {
        ...init, cache: 'no-store', credentials: 'same-origin', signal: controller.signal,
        headers: { 'content-type': 'application/json', ...init.headers },
      });
      const data = await response.json().catch(() => null);
      if (response.ok && data !== null) return data as T;
      const message = response.status === 401 && url !== '/api/auth/login' ? 'Your studio session has expired. Lock the studio and sign in again.'
        : data?.error ?? `The studio returned an incomplete response (${response.status}). Please retry.`;
      throw new StudioRequestError(message, response.status, data?.activeJob);
    } catch (cause) {
      if (init.signal?.aborted) throw cause;
      failure = cause instanceof StudioRequestError ? cause : new StudioRequestError(
        controller.signal.aborted ? 'The studio request timed out. Your cloud job may still be running.'
          : 'Connection to the studio was interrupted. Check your connection and retry. Any accepted cloud job continues running.');
    } finally {
      clearTimeout(timer);
      init.signal?.removeEventListener('abort', abort);
    }
    if (attempt === attempts - 1 || (failure.status > 0 && failure.status < 500)) throw failure;
    await new Promise(resolve => setTimeout(resolve, options.retryDelayMs ?? 750 * (attempt + 1)));
  }
  throw new Error('Request could not be completed');
}

const mediaTypes: Record<string, string> = {
  mp3: 'audio/mpeg', wav: 'audio/wav', flac: 'audio/flac',
  aif: 'audio/aiff', aiff: 'audio/aiff', m4a: 'audio/mp4', ogg: 'audio/ogg',
};
export function audioUploadType(file: { name: string; type: string }) {
  // Mobile file providers frequently supply no MIME type or application/octet-stream.
  // This is a transport label, not proof of validity. The cloud decoder validates content.
  const type = mediaTypes[file.name.split('.').pop()?.toLowerCase() ?? ''];
  if (!type) throw new Error('Choose an MP3, WAV, FLAC, AIFF, M4A or OGG recording.');
  return type;
}

/** Serial polling: no overlapping reads and no updates after the view is replaced. */
export function pollSerial<T>(read: (signal: AbortSignal) => Promise<T>, receive: (value: T) => boolean,
  failed: (error: Error) => void, delayMs = 3000) {
  const controller = new AbortController();
  let timer: ReturnType<typeof setTimeout>;
  async function tick() {
    let again = true;
    try { const value = await read(controller.signal); if (!controller.signal.aborted) again = receive(value); }
    catch (error) { if (!controller.signal.aborted) failed(error as Error); }
    if (!controller.signal.aborted && again) timer = setTimeout(tick, delayMs);
  }
  void tick();
  return () => { controller.abort(); clearTimeout(timer); };
}
