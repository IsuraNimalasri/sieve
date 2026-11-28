project start 
- ``cd gateway_python``
- `` uv init --package . ``


project start

```uv run python -m gateway_python.main``


testing 

```npx @usebruno/cli run --env local``

Generate Token 

```
uv run python -c '
import time, jwt
now = int(time.time())
print(jwt.encode(
    {"sub": "alice", "roles": ["pro"], "tier": "pro", "iss": "sieve-auth", "aud": "sieve-gateway", "exp": now + 86400},
    "change-me-in-production-32bytes!",
    algorithm="HS256",
))
'
```