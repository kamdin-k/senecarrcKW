# Ping Service (pingsvc)

A lightweight Go-based service that monitors network connectivity by periodically pinging a list of target hosts and publishing the results to Redis.

## Features

- Pings multiple targets at configurable intervals
- Publishes ping events to Redis channel `pings:events`
- Stores latest ping state in Redis hash `pings:state`
- Configurable via command-line flags or environment variables
- Docker-ready with health checks

## Configuration

| Flag | Environment Variable | Default | Description |
|------|----------------------|---------|-------------|
| `-redis` | `REDIS_URL` | `redis:6379` | Redis server address |
| `-interval` | N/A | `1s` | Ping interval per host |
| `-timeout` | N/A | `800ms` | Per-host ping timeout |
| `-targets` | N/A | Built-in list | File with newline-separated targets |

If no targets file is provided, it defaults to pinging `8.8.8.8` and `1.1.1.1`.

## Usage

### Running with Docker Compose

This service is included in the project's Docker Compose setup. Ensure the following environment variables are set:

- `DOCKER_IMAGE_PINGSVC`: Docker image for pingsvc
- `TAG`: Image tag (defaults to `latest`)

Then run:

```bash
docker compose up pingsvc -d
```

### Monitoring Events

To subscribe to ping events in real-time:
Í
```bash
docker exec -it <redis-container-name> redis-cli

SUBSCRIBE pings:events
```

Replace `<redis-container-name>` with the actual name of your Redis container (e.g., `seneca-rcc-redis-1`).

Events are published as JSON objects with the following structure:

```json
{
  "addr": "8.8.8.8",
  "ok": true,
  "rtt_ms": 12.345,
  "ts": 1642370000000,
  "interval_ms": 1000
}
```

### Building Locally

```bash
cd pingsvc
go build -o pingsvc ./cmd/pingsvc
./pingsvc -redis localhost:6379 -targets targets.txt
```

## Dependencies

- [github.com/go-ping/ping](https://github.com/go-ping/ping) for ICMP pings
- [github.com/redis/go-redis/v9](https://github.com/redis/go-redis/redis/v9) for Redis client
- golang.org/x/time for time utilities

## Health Check

The service includes a Docker health check that verifies the pingsvc process is running.