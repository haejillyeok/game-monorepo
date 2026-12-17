import { useState } from "react";

export function useRoomInvite(id: string) {
  const [notice, setNotice] = useState("");

  async function invite() {
    try {
      await navigator.clipboard.writeText(location.origin + "/?invite=" + encodeURIComponent(id));
      setNotice("초대 링크가 복사되었습니다.");
    } catch {
      setNotice("링크를 복사하지 못했어요. 클립보드 권한을 확인해 주세요.");
    }
  }

  return { notice, setNotice, invite };
}
