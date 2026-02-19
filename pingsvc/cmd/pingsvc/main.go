package main

import (
	"context"
	"encoding/json"
	"flag"
	"log"
	"os"
	"os/signal"
	"sync"
	"syscall"
	"time"

	"github.com/go-ping/ping"
	"github.com/redis/go-redis/v9"
)

type Event struct {
	Addr     string  `json:"addr"`
	OK       bool    `json:"ok"`
	RTTMs    float64 `json:"rtt_ms,omitempty"`
	Err      string  `json:"err,omitempty"`
	TS       int64   `json:"ts"`
	Interval int64   `json:"interval_ms"`
}

func nowMs() int64 { return time.Now().UnixNano() / int64(time.Millisecond) }

func main() {
	redisAddr := flag.String("redis", getenv("REDIS_URL", "redis:6379"), "redis address")
	interval := flag.Duration("interval", 1*time.Second, "ping interval per host")
	timeout := flag.Duration("timeout", 800*time.Millisecond, "per-host timeout")
	targetsFile := flag.String("targets", "", "file with newline-separated targets (overrides built-in list)")

	workerCount := flag.Int("workers", 500, "number of concurrent ping workers")
	batchSize := flag.Int("batch", 500, "redis pipeline batch size")
	batchFlushMs := flag.Int("batch-flush-ms", 200, "max milliseconds before flushing a partial batch")

	flag.Parse()

	// load targets (same as your code; replaced for brevity with stub)
	targets := loadTargets(*targetsFile)

	rdb := redis.NewClient(&redis.Options{Addr: *redisAddr})
	ctx := context.Background()
	if err := waitForRedis(ctx, rdb, 30*time.Second); err != nil {
		log.Fatalf("redis not available: %v", err)
	}

	// pre-seed state (unchanged)
	for _, t := range targets {
		ev := Event{Addr: t, OK: false, TS: nowMs(), Interval: int64(interval.Milliseconds())}
		raw, _ := json.Marshal(ev)
		_ = rdb.HSet(ctx, "pings:state", t, raw).Err()
	}

	log.Printf("starting pingsvc: %d targets, interval=%v, timeout=%v, redis=%s, workers=%d, batch=%d",
		len(targets), *interval, *timeout, *redisAddr, *workerCount, *batchSize)

	// Channels
	jobs := make(chan string, len(targets))    // job queue per tick; buffered by #targets
	results := make(chan []byte, 4**batchSize) // events produced by workers (raw JSON)

	// Worker pool: each worker runs a loop and reuses one ping.Pinger instance.
	var wg sync.WaitGroup
	workerCtx, workerCancel := context.WithCancel(context.Background())
	for i := 0; i < *workerCount; i++ {
		wg.Add(1)
		go func(id int) {
			defer wg.Done()
			// Each worker reuses a pinger instance. We create a placeholder here and
			// reconstruct with NewPinger for each address because NewPinger needs the address.
			// However we reuse allocation-heavy resources per worker (not per ping tick).
			for {
				select {
				case <-workerCtx.Done():
					return
				case addr, ok := <-jobs:
					if !ok {
						return
					}
					// Create per-attempt pinger but worker-scoped to reduce concurrent creation rate:
					p, err := ping.NewPinger(addr)
					if err != nil {
						ev := Event{Addr: addr, TS: nowMs(), Interval: int64(interval.Milliseconds()), OK: false, Err: err.Error()}
						raw, _ := json.Marshal(ev)
						select {
						case results <- raw:
						default:
						}
						continue
					}
					p.SetPrivileged(false)
					p.Count = 1
					p.Timeout = *timeout
					if err := p.Run(); err != nil {
						ev := Event{Addr: addr, TS: nowMs(), Interval: int64(interval.Milliseconds()), OK: false, Err: err.Error()}
						raw, _ := json.Marshal(ev)
						select {
						case results <- raw:
						default:
						}
						continue
					}
					stats := p.Statistics()
					ev := Event{Addr: addr, TS: nowMs(), Interval: int64(interval.Milliseconds())}
					if stats.PacketsRecv < 1 {
						ev.OK = false
						ev.Err = "no reply"
					} else {
						ev.OK = true
						ev.RTTMs = float64(stats.AvgRtt.Microseconds()) / 1000.0
					}
					raw, _ := json.Marshal(ev)
					// send result; drop if results channel is full to avoid blocking workers
					select {
					case results <- raw:
					default:
					}
				}
			}
		}(i)
	}

	// Redis batcher: collects events and pipelines HSET+PUBLISH
	batcherCtx, batcherCancel := context.WithCancel(context.Background())
	var batchWg sync.WaitGroup
	batchWg.Add(1)
	go func() {
		defer batchWg.Done()
		ticker := time.NewTicker(time.Duration(*batchFlushMs) * time.Millisecond)
		defer ticker.Stop()

		buf := make([][]byte, 0, *batchSize)
		flush := func() {
			if len(buf) == 0 {
				return
			}
			pipe := rdb.Pipeline()
			for _, raw := range buf {
				// preserve raw; we can reuse string conversion to limit allocations
				s := string(raw)
				pipe.Publish(context.Background(), "pings:events", s)
				pipe.HSet(context.Background(), "pings:state", jsonAddr(raw), s)
			}
			_, err := pipe.Exec(context.Background())
			if err != nil {
				log.Printf("redis pipeline exec error: %v", err)
			}
			buf = buf[:0]
		}

		for {
			select {
			case <-batcherCtx.Done():
				flush()
				return
			case raw, ok := <-results:
				if !ok {
					flush()
					return
				}
				buf = append(buf, raw)
				if len(buf) >= *batchSize {
					flush()
				}
			case <-ticker.C:
				flush()
			}
		}
	}()

	// Tick loop: enqueue all targets each interval
	ticker := time.NewTicker(*interval)
	defer ticker.Stop()

	// graceful shutdown signals
	sig := make(chan os.Signal, 1)
	signal.Notify(sig, syscall.SIGINT, syscall.SIGTERM)

loop:
	for {
		select {
		case <-sig:
			break loop
		case <-ticker.C:
			// non-blocking enqueue: if jobs buffer is full we skip (or change to block if desired)
			for _, t := range targets {
				select {
				case jobs <- t:
				default:
					// queue full: drop or log. Dropping avoids piling up.
				}
			}
		}
	}

	// shutdown: stop producers, close channels, wait
	workerCancel()
	close(jobs)
	wg.Wait()

	// close results -> allow batcher to finish
	close(results)
	batcherCancel()
	batchWg.Wait()

	log.Println("shutting down")
}

// jsonAddr extracts "addr" value from raw JSON without full unmarshal.
// Since we control Event shape, it's safe to parse simply.
// For simplicity in this example we unmarshal; in hot code use a custom fast extractor.
func jsonAddr(raw []byte) string {
	var ev Event
	_ = json.Unmarshal(raw, &ev)
	return ev.Addr
}

// loadTargets is placeholder — implement same as your original logic:
func loadTargets(targetsFile string) []string {
	// simplified: same behavior as your code
	if targetsFile != "" {
		b, _ := os.ReadFile(targetsFile)
		// reuse your splitLines implementation
		return splitLines(string(b))
	}
	return []string{"8.8.8.8", "1.1.1.1"}
}

// getenv, splitLines, waitForRedis copied/kept from your original code
func getenv(k, d string) string {
	if v := os.Getenv(k); v != "" {
		return v
	}
	return d
}

func splitLines(s string) []string {
	out := []string{}
	cur := ""
	for _, r := range s {
		if r == '\n' || r == '\r' {
			if cur != "" {
				out = append(out, cur)
				cur = ""
			}
			continue
		}
		cur += string(r)
	}
	if cur != "" {
		out = append(out, cur)
	}
	return out
}

func waitForRedis(ctx context.Context, rdb *redis.Client, timeout time.Duration) error {
	deadline := time.Now().Add(timeout)
	for {
		err := rdb.Ping(ctx).Err()
		if err == nil {
			return nil
		}
		if time.Now().After(deadline) {
			return err
		}
		time.Sleep(500 * time.Millisecond)
	}
}
