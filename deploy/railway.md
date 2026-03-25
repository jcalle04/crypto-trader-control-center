# Railway deploy (worker)

1. Create new project from this directory.
2. Set service start command:

```bash
ctb paper
```

3. Add env vars from `.env`.
4. Mount persistent volume for `/app/state` and `/app/reports`.
