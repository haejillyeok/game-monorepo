const users = "/api/v1/users";

export type Guest = { publicId: string };

async function readGuest(response: Response): Promise<Guest> {
  if (!response.ok) throw new Error("게스트 요청 실패");

  const { data } = await response.json();
  if (typeof data?.public_id !== "string" || !data.public_id.trim()) {
    throw new Error("게스트 정보 누락");
  }

  return { publicId: data.public_id };
}

export async function getGuest(signal: AbortSignal): Promise<Guest | null> {
  const response = await fetch(`${users}/me`, { cache: "no-store", signal });
  if (response.status === 401) {
    const body = await response.json();
    if (body?.error?.code === "USER_SESSION_REQUIRED") return null;
    throw new Error("게스트 인증 실패");
  }

  return readGuest(response);
}

export async function createGuest(signal: AbortSignal): Promise<Guest> {
  const response = await fetch(users, { method: "POST", signal });
  return readGuest(response);
}
