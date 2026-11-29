
## Init Steup
```
1. docker compose -f docker-compose-python.yml up -d postgres
2. uv run python -m gateway_python.db.seed 
3. docker compose -f docker-compose-python.yml up 
```

## Bruno Test
```
npx @usebruno/cli run --env local

```