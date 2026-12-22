package storage

import (
	"bytes"
	"encoding/json"
	"errors"
	"io"
	"net/http"
	"sync"
	"sync/atomic"
	"time"
)

const (
	batchDelay = 3 * time.Millisecond
	busyDelay  = 8 * time.Millisecond
	batchLimit = 10
)

type d1 struct {
	client                                   *http.Client
	base, batchURL, database, token, loadKey string
	individual, shared                       atomic.Bool
	inFlight                                 atomic.Int32
	mu                                       sync.Mutex
	group                                    []pendingWrite
}

var ErrReply = errors.New("D1 응답을 확인할 수 없습니다")

func (d *d1) post(url string, payload, reply any) error {
	data, err := json.Marshal(payload)
	if err != nil {
		return err
	}
	req, err := http.NewRequest("POST", url, bytes.NewReader(data))
	if err != nil {
		return err
	}
	req.Header.Set("Content-Type", "application/json")
	limit := int64(65536)
	if url != d.batchURL {
		req.Header.Set("Authorization", "Bearer "+d.token)
		limit = 8 << 20
	}
	if d.loadKey != "" {
		req.Header.Set("x-load-key", d.loadKey)
	}
	res, err := d.client.Do(req)
	if err != nil {
		return err
	}
	defer res.Body.Close()
	data, err = io.ReadAll(io.LimitReader(res.Body, limit+1))
	if err != nil || int64(len(data)) > limit || res.StatusCode != 200 || json.Unmarshal(data, reply) != nil {
		return ErrReply
	}
	return nil
}

func (d *d1) Read(q string, args ...any) ([][]any, error) {
	var response struct {
		Success bool
		Result  []struct{ Results struct{ Rows [][]any } }
	}
	if args == nil {
		args = []any{}
	}
	if err := d.post(d.base+"/raw", Statement{q, args}, &response); err != nil {
		return nil, err
	}
	if !response.Success || len(response.Result) != 1 || response.Result[0].Results.Rows == nil {
		return nil, ErrReply
	}
	return response.Result[0].Results.Rows, nil
}

type receipt struct {
	ok  bool
	err error
}

type pendingWrite struct {
	st     Statement
	result chan receipt
}

type batchRequest struct {
	Database   string `json:"database"`
	Batch      any    `json:"batch"`
	Individual bool   `json:"individual,omitempty"`
	SharedSQL  string `json:"sharedSql,omitempty"`
}

type batchReply struct {
	Written   *bool
	Results   []*bool
	SharedSQL bool
}

func (d *d1) Write(batch []Statement) (bool, error) {
	if len(batch) > 1 {
		var reply batchReply
		err := d.post(d.batchURL, batchRequest{Database: d.database, Batch: batch}, &reply)
		if err != nil {
			return false, err
		}
		if reply.Written == nil {
			return false, ErrReply
		}
		return *reply.Written, nil
	}
	item := pendingWrite{batch[0], make(chan receipt, 1)}
	if !d.individual.Load() {
		d.flush([]pendingWrite{item})
	} else {
		d.mu.Lock()
		d.group = append(d.group, item)
		if len(d.group) == 1 {
			// 다른 묶음의 응답을 기다리는 중에만 HTTP 호출을 더 모은다.
			delay := batchDelay
			if d.inFlight.Load() > 0 {
				delay = busyDelay
			}
			time.AfterFunc(delay, func() {
				d.mu.Lock()
				if len(d.group) == 0 || d.group[0].result != item.result {
					d.mu.Unlock()
					return
				}
				group := d.group
				d.group = nil
				d.mu.Unlock()
				d.flush(group)
			})
		}
		var full []pendingWrite
		if len(d.group) == batchLimit {
			full = d.group
			d.group = nil
		}
		d.mu.Unlock()
		if full != nil {
			d.flush(full)
		}
	}
	r := <-item.result
	return r.ok, r.err
}

func (d *d1) batchPayload(group []pendingWrite) batchRequest {
	request := batchRequest{Database: d.database, Individual: true}
	sql := group[0].st.SQL
	shared := d.shared.Load() && len(group) > 1 && sql != ""
	for _, item := range group[1:] {
		if item.st.SQL != sql {
			shared = false
			break
		}
	}

	// 같은 SQL을 공유하는 묶음에는 각 객실의 매개변수만 담는다.
	if shared {
		params := make([][]any, len(group))
		for i, item := range group {
			params[i] = item.st.Params
		}
		request.SharedSQL = sql
		request.Batch = params
	} else {
		statements := make([]Statement, len(group))
		for i, item := range group {
			statements[i] = item.st
		}
		request.Batch = statements
	}
	return request
}

func (d *d1) flush(group []pendingWrite) {
	payload := d.batchPayload(group)
	var reply batchReply
	d.inFlight.Add(1)
	err := d.post(d.batchURL, payload, &reply)
	d.inFlight.Add(-1)
	individual := reply.Results != nil
	if !individual && len(group) == 1 {
		reply.Results = []*bool{reply.Written}
	}
	if len(group) != len(reply.Results) {
		err = ErrReply
	}
	for _, flag := range reply.Results {
		if flag == nil {
			err = ErrReply
		}
	}
	d.individual.Store(err == nil && individual)
	d.shared.Store(err == nil && reply.SharedSQL)
	for i, item := range group {
		if err != nil {
			item.result <- receipt{false, err}
		} else {
			item.result <- receipt{*reply.Results[i], nil}
		}
	}
}
