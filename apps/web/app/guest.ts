const users = "/api/v1/users";

export async function enterLobby(): Promise<string> {
  const signal = AbortSignal.timeout(12000);
  let response = await fetch(`${users}/me`, { cache: "no-store", signal });

  if (response.status === 401) {
    response = await fetch(users, { method: "POST", signal });
  }

  if (!response.ok) throw new Error("게스트 요청 실패");

  const { data } = await response.json();
  if (typeof data?.public_id !== "string" || !data.public_id.trim()) {
    throw new Error("게스트 정보 누락");
  }

  return data.public_id;
}
