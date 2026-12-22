package storage

import (
	"encoding/json"
	"net/http"
	"net/http/httptest"
	"sync/atomic"
	"testing"
)

func TestMalformedBatchDoesNotReplay(t *testing.T) {
	var calls atomic.Int32
	server := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		calls.Add(1)
		w.Write([]byte(`{"results":[true,null]}`))
	}))
	defer server.Close()
	d := &d1{client: server.Client(), batchURL: server.URL, database: "fake"}
	group := []pendingWrite{{Statement{"UPDATE", []any{}}, make(chan receipt, 1)}, {Statement{"UPDATE", []any{}}, make(chan receipt, 1)}}
	d.flush(group)
	for _, item := range group {
		if result := <-item.result; result.err == nil || result.ok {
			t.Fatal(result)
		}
	}
	if calls.Load() != 1 {
		t.Fatal(calls.Load())
	}
}

func TestSharedBatchReturnsEachWriteResult(t *testing.T) {
	var requests atomic.Int32
	server := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		requests.Add(1)
		var req struct {
			SharedSQL string
			Batch     [][]int
		}
		if err := json.NewDecoder(r.Body).Decode(&req); err != nil || req.SharedSQL != "UPDATE" || len(req.Batch) != batchLimit {
			t.Error("묶음 요청", err, req)
			http.Error(w, "invalid", 400)
			return
		}
		flags := make([]bool, len(req.Batch))
		for i, params := range req.Batch {
			flags[i] = params[0]%2 == 0
		}
		json.NewEncoder(w).Encode(map[string]any{"results": flags, "sharedSql": true})
	}))
	defer server.Close()
	d := &d1{client: server.Client(), batchURL: server.URL, database: "fake"}
	d.shared.Store(true)
	d.individual.Store(true)
	// 타이머에 의존하지 않고 마지막 한 건이 묶음을 즉시 전송하는지 검사한다.
	pending := make([]pendingWrite, batchLimit-1)
	for i := range pending {
		pending[i] = pendingWrite{Statement{"UPDATE", []any{i}}, make(chan receipt, 1)}
	}
	d.group = pending
	ok, err := d.Write([]Statement{{"UPDATE", []any{batchLimit - 1}}})
	if err != nil || ok != ((batchLimit-1)%2 == 0) || requests.Load() != 1 {
		t.Fatal(ok, err, requests.Load())
	}
	for i, item := range pending {
		result := <-item.result
		if result.err != nil || result.ok != (i%2 == 0) {
			t.Fatal(i, result)
		}
	}
}

func BenchmarkBatchPayload(b *testing.B) {
	d := &d1{database: "test"}
	d.shared.Store(true)
	group := make([]pendingWrite, 4)
	for i := range group {
		group[i].st = Statement{"UPDATE rooms SET game_state=? WHERE id=?", []any{"게임 상태", i}}
	}
	b.ReportAllocs()
	for b.Loop() {
		if _, err := json.Marshal(d.batchPayload(group)); err != nil {
			b.Fatal(err)
		}
	}
}

func TestMixedBatchKeepsStatements(t *testing.T) {
	d := &d1{database: "test"}
	d.shared.Store(true)
	group := []pendingWrite{{st: Statement{"UPDATE A", []any{1}}}, {st: Statement{"UPDATE B", []any{2}}}}
	request := d.batchPayload(group)
	statements, ok := request.Batch.([]Statement)
	if !ok || request.SharedSQL != "" || !request.Individual || len(statements) != 2 || statements[0].SQL != "UPDATE A" || statements[1].SQL != "UPDATE B" {
		t.Fatal(request)
	}
}
