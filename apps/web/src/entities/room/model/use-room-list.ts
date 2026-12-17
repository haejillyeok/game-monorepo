import { useEffect, useState } from "react";
import { ApiError } from "../../../shared/api";
import { pageSize, searchRooms } from "../api/rooms";
import type { RoomSummary } from "./room";

export function useRoomList(onExpired: () => void, invite = "") {
  const [query, setQuery] = useState({ q: invite, pages: 1, exact: Boolean(invite) });
  const [rooms, setRooms] = useState<RoomSummary[]>([]);
  const [loading, setLoading] = useState(true);
  const [failed, setFailed] = useState(false);
  const [more, setMore] = useState(false);

  useEffect(() => {
    let timer: ReturnType<typeof setTimeout>;
    let active: AbortController | undefined;

    async function load() {
      clearTimeout(timer);
      if (document.hidden || active) return;
      active = new AbortController();
      const { signal } = active;

      try {
        const result = new Map<string, RoomSummary>();
        let full = false;
        for (let page = 0; page < query.pages; page++) {
          const items = await searchRooms(query.q, page * pageSize, signal);
          if (signal.aborted) return;
          for (const item of items) {
            if (!query.exact || item.id === query.q) result.set(item.id, item);
          }
          if (query.exact && result.size) break;
          full = items.length === pageSize;
          if (!full) break;
        }
        setRooms([...result.values()]);
        setMore(full && (!query.exact || !result.size));
        setFailed(false);
      } catch (error) {
        if (signal.aborted) return;
        if (error instanceof ApiError && error.status === 401) onExpired();
        else setFailed(true);
      } finally {
        if (!signal.aborted) {
          setLoading(false);
          active = undefined;
          timer = setTimeout(load, 5000);
        }
      }
    }

    function visibilityChanged() {
      if (!document.hidden) void load();
      else {
        clearTimeout(timer);
        active?.abort();
        active = undefined;
      }
    }

    setLoading(true);
    setFailed(false);
    void load();
    document.addEventListener("visibilitychange", visibilityChanged);
    return () => {
      clearTimeout(timer);
      active?.abort();
      document.removeEventListener("visibilitychange", visibilityChanged);
    };
  }, [query, onExpired]);

  function search(term: string) {
    setRooms([]);
    setQuery({ q: term.trim(), pages: 1, exact: false });
  }

  return {
    rooms, loading, failed, more, exact: query.exact, q: query.q, search,
    retry: () => setQuery({ ...query }),
    loadMore: () => setQuery({ ...query, pages: query.pages + 1 }),
  };
}
