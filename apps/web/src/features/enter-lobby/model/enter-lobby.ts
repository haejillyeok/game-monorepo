import { createGuest, getGuest, type Guest } from "../../../entities/guest";

export async function enterLobby(): Promise<Guest> {
  const signal = AbortSignal.timeout(12_000);
  const guest = await getGuest(signal);
  return guest ?? createGuest(signal);
}
