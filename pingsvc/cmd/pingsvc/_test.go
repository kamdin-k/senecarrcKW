type mockPinger struct {
    rng        *rand.Rand
    failRate   float64   // 0.0–1.0: probability of marking target down
    baseRTTMs  float64   // typical base round‑trip
    jitterMs   float64   // extra random jitter
}

func NewMockPinger(seed int64, failRate, baseRTTMs, jitterMs float64) *mockPinger {
    return &mockPinger{
        rng:       rand.New(rand.NewSource(seed)),
        failRate:  failRate,
        baseRTTMs: baseRTTMs,
        jitterMs:  jitterMs,
    }
}

func (m *mockPinger) Ping(ctx context.Context, addr string, timeout time.Duration) PingResult {
    if ctx.Err() != nil {
        return PingResult{OK: false, Err: ctx.Err().Error()}
    }

    if m.rng.Float64() < m.failRate {
        return PingResult{OK: false}
    }

    jitter := m.rng.Float64()*2*m.jitterMs - m.jitterMs
    rtt := m.baseRTTMs + jitter
    if rtt < 1.0 {
        rtt = 1.0
    }

    return PingResult{
        OK:    true,
        RTTMs: rtt,
    }
}
func TestMain(m *testing.M) {
    // Swap in mock for all tests
    pinger = NewMockPinger(12345, 0.1, 50.0, 40.0)
    os.Exit(m.Run())
}