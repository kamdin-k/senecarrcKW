package main

import (
	"context"
	"encoding/json"
	"flag"
	"fmt"
	"log"
	"os"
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

func pingOnce(addr string, timeout time.Duration) (time.Duration, error) {
	p, err := ping.NewPinger(addr)
	if err != nil {
		return 0, err
	}
	p.SetPrivileged(false) // prefer unprivileged mode; set true if you run with NET_RAW
	p.Count = 1
	p.Timeout = timeout
	if err := p.Run(); err != nil {
		return 0, err
	}
	stats := p.Statistics()
	if stats.PacketsRecv < 1 {
		return 0, fmt.Errorf("no reply")
	}
	return stats.AvgRtt, nil
}

func main() {
	// Simple flags / env-driven config
	redisAddr := flag.String("redis", getenv("REDIS_URL", "redis:6379"), "redis address")
	interval := flag.Duration("interval", 1*time.Second, "ping interval per host")
	timeout := flag.Duration("timeout", 800*time.Millisecond, "per-host timeout")
	targetsFile := flag.String("targets", "", "file with newline-separated targets (overrides built-in list)")
	flag.Parse()

	// Load targets
	var targets []string
	if *targetsFile != "" {
		f, err := os.ReadFile(*targetsFile)
		if err != nil {
			log.Fatalf("read targets file: %v", err)
		}
		for _, line := range splitLines(string(f)) {
			if line != "" {
				targets = append(targets, line)
			}
		}
	} else {
		// Replace these with your list or mount a file via docker-compose
		targets = []string{"8.8.8.8", "1.1.1.1"}
	}

	rdb := redis.NewClient(&redis.Options{
		Addr: *redisAddr,
	})

	ctx := context.Background()
	// Try pinging redis until ready
	if err := waitForRedis(ctx, rdb, 30*time.Second); err != nil {
		log.Fatalf("redis not available: %v", err)
	}

	// Pre-seed state
	for _, t := range targets {
		ev := Event{Addr: t, OK: false, TS: nowMs(), Interval: int64(interval.Milliseconds())}
		raw, _ := json.Marshal(ev)
		_ = rdb.HSet(ctx, "pings:state", t, raw).Err()
	}

	ticker := time.NewTicker(*interval)
	defer ticker.Stop()

	log.Printf("starting pingsvc: %d targets, interval=%v, timeout=%v, redis=%s", len(targets), *interval, *timeout, *redisAddr)

	for range ticker.C {
		start := time.Now()
		for _, addr := range targets {
			// Launch goroutine per target (for large scale replace with worker pool)
			go func(a string) {
				rtt, err := pingOnce(a, *timeout)
				ev := Event{Addr: a, TS: nowMs(), Interval: int64(interval.Milliseconds())}
				if err != nil {
					ev.OK = false
					ev.Err = err.Error()
				} else {
					ev.OK = true
					ev.RTTMs = float64(rtt.Microseconds()) / 1000.0
				}
				raw, _ := json.Marshal(ev)
				// publish event and write latest state
				_ = rdb.Publish(ctx, "pings:events", raw).Err()
				_ = rdb.HSet(ctx, "pings:state", a, raw).Err()
			}(addr)
		}
		// Best-effort throttle: if pings took longer than interval we continue immediately
		_ = start
	}
}

// helpers

func nowMs() int64 { return time.Now().UnixNano() / int64(time.Millisecond) }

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
