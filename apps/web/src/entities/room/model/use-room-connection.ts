import { useCallback, useEffect, useRef, useState } from "react";
import { type ChatMessage, ApiError, RoomErrorCode } from "../../../shared/api";
import { getRoom, leaveRoom, watchRoom } from "../api/rooms";
import type { RoomDetail } from "./room";

type State = "connecting" | "online" | "offline" | "expired" | "left";
const delays = [300, 700, 1500, 2500];

function terminal(error: unknown) {
  if (!(error instanceof ApiError)) return;
  if (error.status === 401) return "expired";
  if (error.code === RoomErrorCode.RoomNotMember || error.code === RoomErrorCode.RoomNotFound) return "left";
}

export function useRoomConnection(id: string) {
  const connection = useRef<ReturnType<typeof watchRoom> | undefined>(undefined);
  const leaveRequested = useRef(false);
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [room, setRoom] = useState<RoomDetail>();
  const [state, setState] = useState<State>("connecting");
  const [attempt, setAttempt] = useState(0);
  const [leaving, setLeaving] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    const controller = new AbortController();
    const { signal } = controller;
    function disconnect() {
      connection.current?.close();
      connection.current = undefined;
    }

    let timer: ReturnType<typeof setTimeout>;
    let retries = 0;
    let consecutiveServerErrors = 0;
    let since = Date.now();

    function retry(code: number) {
      if (signal.aborted) return;
      clearTimeout(timer);
      disconnect();
      if (leaveRequested.current) return;

      consecutiveServerErrors = code === 1011 ? consecutiveServerErrors + 1 : 0;
      const delay = delays[retries];
      if (delay === undefined || Date.now() - since + delay >= 9500 || consecutiveServerErrors > 2) {
        setState("offline");
        return;
      }
      retries++;
      setState("connecting");
      timer = setTimeout(connect, code === 1000 || code === 1008 ? 0 : delay);
    }

    async function connect() {
      if (leaveRequested.current) return;
      try {
        const current = await getRoom(id, AbortSignal.any([signal, AbortSignal.timeout(2200)]));
        if (signal.aborted || leaveRequested.current) return;
        setRoom(current);
        setMessages([]);
        connection.current = watchRoom(id, snapshot => {
          clearTimeout(timer);
          retries = 0;
          consecutiveServerErrors = 0;
          setRoom(snapshot);
          setState("online");
        }, code => {
          if (retries === 0) since = Date.now();
          retry(code);
        }, message => setMessages(history => [...history.slice(-99), message]));
        timer = setTimeout(() => retry(1006), 3000);
      } catch (cause) {
        if (signal.aborted || leaveRequested.current) return;
        const end = terminal(cause);
        if (end) setState(end);
        else retry(1006);
      }
    }

    setState("connecting");
    void connect();
    return () => {
      controller.abort();
      clearTimeout(timer);
      disconnect();
    };
  }, [id, attempt]);

  async function leave() {
    if (leaveRequested.current) return;
    leaveRequested.current = true;
    setLeaving(true);
    setError("");

    try {
      await leaveRoom(id);
      connection.current?.close();
      setState("left");
    } catch (cause) {
      const end = terminal(cause);
      if (end) {
        connection.current?.close();
        setState(end);
        return;
      }

      leaveRequested.current = false;
      setLeaving(false);
      setError("퇴장을 확인하지 못했어요. 다시 시도해 주세요.");
      if (!connection.current) reconnect();
    }
  }

  const reconnect = useCallback(() => setAttempt(n => n + 1), []);
  function sendChat(text: string) {
    return connection.current?.sendChat(text) ?? Promise.resolve("UNAVAILABLE");
  }

  return { room, messages, sendChat, state, error, leaving, leave, reconnect };
}
