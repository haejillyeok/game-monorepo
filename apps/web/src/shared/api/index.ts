export class ApiError extends Error {
  constructor(readonly status: number, readonly code: string, message: string) {
    super(message);
  }
}

export async function request(url: string, init: RequestInit = {}): Promise<unknown> {
  const timeout = AbortSignal.timeout(12_000);
  const response = await fetch(url, {
    cache: "no-store",
    ...init,
    signal: init.signal ? AbortSignal.any([init.signal, timeout]) : timeout,
  });
  if (response.status === 204) return;

  const body = await response.json().catch(() => null);
  if (!response.ok) {
    const error = body?.error;
    throw new ApiError(response.status, error?.code, typeof error?.detail === "string"
      ? error.detail : "요청을 처리할 수 없습니다.");
  }
  return body?.data;
}
