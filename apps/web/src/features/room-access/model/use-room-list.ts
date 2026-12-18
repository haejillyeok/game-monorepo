import { useInfiniteQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useState, useSyncExternalStore } from "react";
import { pageSize, searchRooms, type RoomSummary } from "../../../entities/room";
import { ApiError } from "../../../shared/api";

const REFRESH_MS = 5000;

function watchVisibility(update: () => void) {
  document.addEventListener("visibilitychange", update);
  return () => document.removeEventListener("visibilitychange", update);
}

function sessionExpired(error: Error | null) {
  return error instanceof ApiError && error.status === 401;
}

function uniqueRooms(pages: RoomSummary[][], invite?: string) {
  const rooms = new Map<string, RoomSummary>();
  for (const page of pages) {
    for (const room of page) {
      if (!invite || room.id === invite) rooms.set(room.id, room);
    }
  }
  return [...rooms.values()];
}

export function useRoomList(onExpired: () => void, invite = "") {
  const client = useQueryClient();
  const visible = useSyncExternalStore(watchVisibility, () => !document.hidden, () => false);
  const [filter, setFilter] = useState({ q: invite, exact: Boolean(invite) });
  const { q, exact } = filter;

  const list = useInfiniteQuery({
    queryKey: ["rooms", filter],
    queryFn: ({ pageParam, signal }) => searchRooms(q, pageParam, signal),
    initialPageParam: 0,
    getNextPageParam(page, _, offset) {
      if (page.length < pageSize || (exact && page.some(room => room.id === q))) return;
      return offset + pageSize;
    },
    select: data => uniqueRooms(data.pages, exact ? q : undefined),
    enabled: query => visible && !sessionExpired(query.state.error),
    refetchInterval: REFRESH_MS,
  });

  useEffect(() => {
    if (!visible) void client.cancelQueries({ queryKey: ["rooms", filter] });
  }, [client, filter, visible]);

  useEffect(() => {
    if (sessionExpired(list.error)) onExpired();
  }, [list.error, onExpired]);

  function search(term: string) {
    const next = term.trim();
    if (!exact && q === next) void client.resetQueries({ queryKey: ["rooms", filter] });
    else setFilter({ q: next, exact: false });
  }

  function loadMore() {
    if (!list.isFetchingNextPage) void list.fetchNextPage();
  }

  return {
    q, exact, search, rooms: list.data ?? [],
    loading: list.isPending || list.isFetchingNextPage,
    failed: list.isError,
    more: list.hasNextPage,
    retry: list.isFetchNextPageError ? loadMore : () => void list.refetch(),
    loadMore,
  };
}
