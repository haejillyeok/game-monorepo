import { ApiError, UserErrorCode, usersApi, type UserResponse } from "../../../shared/api";

export type Guest = { publicId: UserResponse["public_id"] };

function readGuest(data: UserResponse): Guest {
  if (typeof data?.public_id !== "string" || !data.public_id.trim()) {
    throw new Error("게스트 정보 누락");
  }

  return { publicId: data.public_id };
}

export async function getGuest(signal: AbortSignal): Promise<Guest | null> {
  try {
    const { data } = await usersApi.getMeApiV1UsersMeGet({}, { signal });
    return readGuest(data);
  } catch (error) {
    if (error instanceof ApiError && error.status === 401 && error.code === UserErrorCode.UserSessionRequired) {
      return null;
    }
    throw error;
  }
}

export async function createGuest(signal: AbortSignal): Promise<Guest> {
  const { data } = await usersApi.createUserApiV1UsersPost({}, { signal });
  return readGuest(data);
}
