// 로컬 계측 이미지에서만 사용하는 구간별 경과 시간과 런타임 통계다.
package timing

import (
	"encoding/json"
	"os"
	"runtime"
	"runtime/metrics"
	"sort"
	"sync"
	"time"
)

var mu sync.Mutex
var samples map[string][]int64
var initial runtime.MemStats
var schedule []uint64

func latency() *metrics.Float64Histogram {
	s := []metrics.Sample{{Name: "/sched/latencies:seconds"}}
	metrics.Read(s)
	return s[0].Value.Float64Histogram()
}

func Start() {
	runtime.ReadMemStats(&initial)
	schedule = latency().Counts
	mu.Lock()
	samples = map[string][]int64{}
	mu.Unlock()
}

func Since(name string, start time.Time) {
	Value(name, time.Since(start).Nanoseconds())
}

func Value(name string, value int64) {
	mu.Lock()
	if samples != nil {
		samples[name] = append(samples[name], value)
	}
	mu.Unlock()
}

func Stop() {
	mu.Lock()
	data := samples
	samples = nil
	mu.Unlock()
	var end runtime.MemStats
	runtime.ReadMemStats(&end)
	result := map[string]any{"gc": end.NumGC - initial.NumGC, "gc_pause_ns": end.PauseTotalNs - initial.PauseTotalNs, "allocated": end.TotalAlloc - initial.TotalAlloc, "allocs": end.Mallocs - initial.Mallocs, "goroutines": runtime.NumGoroutine()}
	h := latency()
	var total, slow uint64
	for i, c := range h.Counts {
		total += c - schedule[i]
		if h.Buckets[i] >= 0.001 {
			slow += c - schedule[i]
		}
	}
	result["sched_samples"] = total
	result["sched_ge_1ms"] = slow
	for key, v := range data {
		sort.Slice(v, func(i, j int) bool { return v[i] < v[j] })
		var sum int64
		for _, n := range v {
			sum += n
		}
		result[key] = map[string]any{"count": len(v), "mean": float64(sum) / float64(len(v)), "p50": v[(len(v)-1)/2], "p95": v[(95*len(v)-1)/100], "p99": v[(99*len(v)-1)/100], "max": v[len(v)-1]}
	}
	b, err := json.Marshal(result)
	if err != nil {
		panic(err)
	}
	if err = os.WriteFile("/tmp/load-time.json", b, 0600); err != nil {
		panic(err)
	}
}
