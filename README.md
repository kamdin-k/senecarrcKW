# Origin
Structure from [`Full stack fastapi boilerplate`]

### Generate Secret Keys

Some environment variables in the `.env` file have a default value of `changethis`.

You have to change them with a secret key, to generate secret keys you can run the following command:

```bash
python -c "import secrets; print(secrets.token_urlsafe(32))"
```

Copy the content and use that as password / secret key. And run that again to generate another secure key.

## Backend Development

Backend docs: [backend/README.md](./backend/README.md).

## Ping service development

pingsvc docs: [pingsvc](./pingsvc/README.md)

## Helpful tips

```bash
docker compose up backend
docker compose watch backend
docker compose logs backend --follow
docker compose exec backend bash
```

```bash
docker compose up pingsvc
```

Redis shortcuts.
```bash
docker compose exec redis redis-cli
SUBSCRIBE pings:events
KEYS *
HGETALL pings:state
```

Connect to backend container.
```bash
bash ./scripts/backend-connect.sh
```

Connect to MySql service.
```bash
bash ./scripts/db-connect.sh 
```

Test pre-start service.
```bash
bash ./scripts/test-local.sh
```

Create openapi api for frontend. 
```bash
bash ./scripts/generate-client.sh
```

## Deployment

### Generate Secret Keys

Some environment variables in the `.env` file have a default value of `changethis`.

You have to change them with a secret key, to generate secret keys you can run the following command:

```bash
python -c "import secrets; print(secrets.token_urlsafe(32))"
```



Deployment docs: [deployment.md](./deployment.md).

## Development

General development docs: [development.md](./development.md).

This includes using Docker Compose, custom local domains, `.env` configurations, etc.


## License

The Full Stack FastAPI Template is licensed under the terms of the MIT license.
